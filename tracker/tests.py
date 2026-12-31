import datetime as dt
import os
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from tracker import mcp_tools
from tracker.models import (Application, Contact, Destination, Document, Profile, Programme, Scholarship, SiteConfig,
                            StatementVersion, Task, VisaItem)
from tracker.services import countries, crypto, fit, liveness, netguard, reference, statements, tracking

User = get_user_model()


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.alice = User.objects.create_user("alice", password="pw-for-tests-1")
        self.bob = User.objects.create_user("bob", password="pw-for-tests-1")
        self.programme = Programme.objects.create(
            university="Example University", name="MSc Testing", country="Canada", level="master",
            min_gpa=3, min_ielts=6.5, currency="CAD", tuition_per_year=20000,
            deadline=timezone.localdate() + dt.timedelta(days=10), url="https://example.org/p")
        self.client.force_login(self.alice)

    def profile(self, user=None, **values):
        profile = Profile.objects.get_or_create(user=user or self.alice)[0]
        for key, value in values.items():
            setattr(profile, key, value)
        profile.save()
        return profile


class FitTests(Base):
    def states(self, profile):
        return [r["state"] for r in fit.check_programme(profile, self.programme)]

    def test_blank_profile_is_unknown_never_a_gap(self):
        self.assertEqual(self.states(self.profile()), ["unknown"] * 3)

    def test_met_and_gap(self):
        profile = self.profile(gpa=3.4, english_test="ielts", english_score=6, budget_per_year=30000,
                               budget_currency="cad")
        self.assertEqual(self.states(profile), ["met", "gap", "met"])

    def test_other_gpa_scale_and_currency_are_not_converted(self):
        profile = self.profile(gpa=4.5, gpa_scale=5, budget_per_year=10, budget_currency="USD")
        self.assertEqual(self.states(profile), ["unknown"] * 3)

    def test_scholarship_nationality(self):
        award = Scholarship(name="A", country="Canada", nationalities="Bangladesh, Nepal")
        self.assertEqual(fit.check_scholarship(self.profile(home_country="bangladesh"), award)[0]["state"], "met")
        self.assertEqual(fit.check_scholarship(self.profile(home_country="India"), award)[0]["state"], "gap")


class TrackingTests(Base):
    def test_shortlist_adds_checklist_once(self):
        first = tracking.track(self.alice, self.programme)
        count = first.items.count()
        self.assertGreater(count, 3)
        self.assertEqual(tracking.track(self.alice, self.programme).items.count(), count)

    def test_calendar_and_offers(self):
        a = tracking.track(self.alice, self.programme)
        self.assertIn("Apply by Example University", self.client.get("/app/calendar.ics").content.decode())
        a.status, a.offer_scholarship, a.living_cost = "offer", 5000, 12000
        a.save()
        self.assertEqual(tracking.offers(self.alice)["CAD"][0]["net"], 27000)

    def test_pages_render(self):
        a = tracking.track(self.alice, self.programme)
        for url in ["/app/", "/app/programmes/", "/app/programmes/add/", "/scholarships/",
                    "/app/for-you/", "/app/visas/", "/app/tasks/", "/app/contacts/", "/app/scholarships/saved/",
                    "/countries/", "/programmes/", "/check/", "/cost/",
                    "/app/scholarships/add/", f"/app/applications/{a.pk}/", "/app/offers/", "/app/profile/",
                    "/app/export/", "/app/delete-account/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_adding_a_scholarship_with_study_levels(self):
        response = self.client.post("/app/scholarships/add/", {
            "name": "My Grant", "country": "Canada", "levels": ["master", "phd"], "gpa_scale": "4"})
        added = Scholarship.objects.get(name="My Grant")
        self.assertRedirects(response, f"/scholarships/{added.pk}/")
        self.assertEqual((added.levels, added.owner), ("master,phd", self.alice))

    def test_privacy_page_is_public_and_linked(self):
        for signed_in in (True, False):
            if not signed_in:
                self.client.logout()
            page = self.client.get("/privacy/")
            self.assertContains(page, "nightly backups")
            self.assertContains(page, 'href="/privacy/"')
        self.assertContains(self.client.get("/signup/"), 'href="/privacy/"')

    def test_closed_signup_leaves_no_links_to_it(self):
        config = SiteConfig.load()
        config.signup_open = False
        config.save()
        self.client.logout()
        award = Scholarship.objects.create(name="Open Award", country="Canada")
        country = Destination.objects.create(country="Testland", slug="testland", visa_name="Student visa",
                                             summary="x", source_url="https://example.org", checked_on=timezone.localdate())
        for url in ["/", f"/scholarships/{award.pk}/", f"/countries/{country.slug}/", "/login/"]:
            self.assertNotContains(self.client.get(url), 'href="/signup/"')

    def test_closed_rounds_are_not_offered(self):
        past = timezone.localdate() - dt.timedelta(days=1)
        Scholarship.objects.create(name="Gone by date", country="Canada", deadline=past)
        Scholarship.objects.create(name="Gone without date", country="Canada", round_closed=True)
        Scholarship.objects.create(name="Still open", country="Canada")
        self.profile(target_level="master")
        for url in ["/app/for-you/", "/check/?level=master"]:
            page = self.client.get(url)
            self.assertContains(page, "Still open")
            self.assertNotContains(page, "Gone ")
        self.assertContains(self.client.get("/scholarships/"), "Closed for this round")

    def test_overdue_items_stay_visible(self):
        Task.objects.create(owner=self.alice, title="Book the test", due=timezone.localdate() - dt.timedelta(days=3))
        page = self.client.get("/app/")
        self.assertContains(page, "<h2>Overdue</h2>")
        self.assertContains(page, "Book the test")
        self.assertNotIn("Book the test", [e["what"] for e in tracking.upcoming(self.alice)])

    def test_password_can_be_changed(self):
        response = self.client.post("/app/password/", {
            "old_password": "pw-for-tests-1", "new_password1": "a-different-phrase-42",
            "new_password2": "a-different-phrase-42"})
        self.assertRedirects(response, "/app/profile/")
        self.alice.refresh_from_db()
        self.assertTrue(self.alice.check_password("a-different-phrase-42"))

    def test_large_pages_are_cut_off(self):
        response = mock.Mock()
        response.iter_content.return_value = iter([b"x" * 1024 * 1024] * 50)
        self.assertEqual(len(netguard._read_capped(response, 30)._content), netguard.MAX_BYTES)
        response.close.assert_called_once()

    def test_country_spellings_match(self):
        profile = self.profile(home_country="bangladesh", target_countries="UK; usa")
        Scholarship.objects.create(name="British Award", country="England", nationalities="Bangladesh")
        self.assertEqual(Scholarship.objects.get().country, "United Kingdom")
        self.assertEqual(countries.names(profile.target_countries), ["United Kingdom", "United States"])
        found = self.client.get("/app/for-you/").context["matches"]
        self.assertEqual([m["s"].name for m in found], ["British Award"])

    def test_profile_saves_picked_countries(self):
        self.client.post("/app/profile/", {"home_country": "Bangladesh", "gpa_scale": "4",
                                           "target_countries": ["Germany", "Canada"]})
        saved = Profile.objects.get(user=self.alice)
        self.assertEqual((saved.home_country, saved.target_countries), ("Bangladesh", "Germany, Canada"))

    def test_own_listings_can_be_edited_and_deleted(self):
        mine = Programme.objects.create(owner=self.alice, university="Typo Uni", name="X", country="Japan",
                                        level="master")
        a = tracking.track(self.alice, mine)
        response = self.client.post(f"/app/programmes/{mine.pk}/edit/", {
            "university": "Right Uni", "name": "X", "country": "Japan", "level": "master", "gpa_scale": "4"})
        self.assertRedirects(response, f"/app/applications/{a.pk}/")
        self.assertEqual(Programme.objects.get(pk=mine.pk).university, "Right Uni")
        self.assertContains(self.client.get(f"/app/programmes/{mine.pk}/delete/"), "Delete for good")
        self.assertTrue(Programme.objects.filter(pk=mine.pk).exists())
        self.client.post(f"/app/programmes/{mine.pk}/delete/")
        self.assertFalse(Programme.objects.filter(pk=mine.pk).exists())
        award = Scholarship.objects.create(owner=self.alice, name="Mine", country="Japan", levels="master,phd")
        self.assertEqual(self.client.get(f"/app/scholarships/{award.pk}/edit/").context["form"].initial["levels"],
                         ["master", "phd"])

    def test_shared_and_other_peoples_listings_cannot_be_changed(self):
        theirs = Programme.objects.create(owner=self.bob, university="Bob Uni", name="X", country="Japan",
                                          level="master")
        for pk in (self.programme.pk, theirs.pk):
            for action in ("edit", "delete"):
                self.assertEqual(self.client.post(f"/app/programmes/{pk}/{action}/").status_code, 404)
        self.assertEqual(Programme.objects.count(), 2)

    def test_error_pages_speak_plainly(self):
        self.assertContains(self.client.get("/nothing-here/"), "Page not found", status_code=404)
        config = SiteConfig.load()
        config.signup_open = False
        config.save()
        self.client.logout()
        self.assertContains(self.client.get("/signup/"), "New accounts are not being taken", status_code=403)

    def test_demo_seed_is_repeatable(self):
        call_command("seed_demo", verbosity=0, stdout=open(os.devnull, "w"))
        call_command("seed_demo", stdout=open(os.devnull, "w"))
        self.assertEqual(Scholarship.objects.count(), 1)


class IsolationTests(Base):
    def test_other_people_get_404(self):
        a = tracking.track(self.alice, self.programme)
        version = statements.save_version(a, "My text", "mine", self.profile())
        private = Programme.objects.create(owner=self.alice, university="Secret Uni", name="X",
                                           country="Japan", level="master")
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(f"/app/applications/{a.pk}/").status_code, 404)
        self.assertEqual(self.client.post(f"/app/applications/{a.pk}/remove/").status_code, 404)
        self.assertEqual(self.client.post(f"/app/applications/{a.pk}/checklist/", {"add": "x"}).status_code, 404)
        self.assertEqual(self.client.post(f"/app/applications/{a.pk}/statement/", {"action": "outline"}).status_code, 404)
        self.assertEqual(self.client.get(f"/app/statements/{version.pk}/download/").status_code, 404)
        self.assertEqual(self.client.post(f"/app/programmes/{private.pk}/track/").status_code, 404)
        self.assertEqual(self.client.post(f"/app/check/programme/{private.pk}/").status_code, 404)
        self.assertNotContains(self.client.get("/app/programmes/"), "Secret Uni")
        self.assertNotIn("Secret Uni", self.client.get("/app/export/").content.decode())

    def test_mcp_is_limited_to_one_account(self):
        a = tracking.track(self.alice, self.programme)
        with mock.patch.dict(os.environ, {"EDUGO_USER": "bob"}):
            self.assertEqual(mcp_tools.list_applications(), [])
            with self.assertRaises(Application.DoesNotExist):
                mcp_tools.add_note(a.pk, "nope")


class StatementTests(Base):
    def ai_profile(self):
        return self.profile(background="Built a library system in Django.", ai_base_url="https://ai.example.org/v1",
                            ai_model="m", ai_key=crypto.encrypt("k"))

    def test_invented_claims_lock_the_draft(self):
        a = tracking.track(self.alice, self.programme)
        reply = mock.Mock(**{"json.return_value": {"choices": [{"message": {
            "content": "I built a library system, then led a team of 40 at Google."}}]}})
        self.ai_profile()
        with mock.patch.object(netguard, "check_public_url"), mock.patch("requests.post", return_value=reply) as post:
            self.client.post(f"/app/applications/{a.pk}/statement/", {"action": "ai"})
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        version = a.statements.get()
        self.assertEqual(version.flags, ["40", "Google"])
        self.assertEqual(self.client.get(f"/app/statements/{version.pk}/download/").status_code, 403)
        self.client.post(f"/app/applications/{a.pk}/statement/", {"action": "approve", "version": version.pk})
        self.assertEqual(self.client.get(f"/app/statements/{version.pk}/download/").status_code, 200)

    def test_private_ai_address_is_refused_for_students(self):
        a = tracking.track(self.alice, self.programme)
        profile = self.ai_profile()
        profile.ai_base_url = "http://127.0.0.1:11434/v1"
        with mock.patch("requests.post") as post, self.assertRaises(statements.DraftError):
            statements.ai_draft(profile, a)
        post.assert_not_called()

    def test_versions_cannot_be_edited(self):
        a = tracking.track(self.alice, self.programme)
        version = statements.save_version(a, "One", "mine", self.profile())
        version.body = "Two"
        with self.assertRaises(ValueError):
            version.save()
        self.assertEqual(StatementVersion.objects.get().body, "One")

    def test_key_is_never_shown(self):
        self.ai_profile()
        stored = Profile.objects.get().ai_key
        for url in ["/app/profile/", "/app/export/"]:
            self.assertNotIn(stored, self.client.get(url).content.decode())


class SafetyTests(Base):
    def test_private_addresses_are_never_fetched(self):
        self.assertEqual(liveness.check_url("http://127.0.0.1/admin"), "unknown")

    def test_closed_open_and_blocked_pages(self):
        for status, text, want in [(404, "", "closed"), (200, "Applications are now CLOSED", "closed"),
                                   (200, "Apply today", "open"), (403, "", "unknown")]:
            with mock.patch.object(netguard, "safe_get", return_value=mock.Mock(status_code=status, text=text)):
                self.assertEqual(liveness.check_url("https://example.org"), want)

    def test_delete_account_needs_the_password(self):
        tracking.track(self.alice, self.programme)
        self.client.post("/app/delete-account/", {"password": "wrong"})
        self.assertTrue(User.objects.filter(username="alice").exists())
        self.client.post("/app/delete-account/", {"password": "pw-for-tests-1"})
        self.assertFalse(User.objects.filter(username="alice").exists())
        self.assertFalse(Application.objects.exists())


class DocumentTests(Base):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        media = override_settings(MEDIA_ROOT=folder.name)
        media.enable()
        self.addCleanup(media.disable)

    def upload(self, name="passport.pdf", content=b"%PDF-1.4 demo", kind="Passport"):
        return self.client.post("/app/documents/", {"file": SimpleUploadedFile(name, content), "kind": kind})

    def test_one_upload_fills_old_and_new_applications(self):
        first = tracking.track(self.alice, self.programme)
        self.upload()
        other = Programme.objects.create(university="Other", name="X", country="Japan", level="master")
        for application in (first, tracking.track(self.alice, other)):
            item = application.items.get(name="Passport")
            self.assertTrue(item.done)
            self.assertEqual(item.document.name, "passport.pdf")
        self.assertContains(self.client.get(f"/app/applications/{first.pk}/"), "passport.pdf")

    def test_wrong_type_size_and_quota_are_refused(self):
        self.upload("evil.html", b"<script>")
        self.upload("fake.pdf", b"<html>")
        self.upload("fake.docx", b"PK\x03\x04 not a zip")
        SiteConfig.objects.update_or_create(pk=1, defaults={"upload_max_mb": 0})
        self.upload()
        SiteConfig.objects.update_or_create(pk=1, defaults={"upload_max_mb": 10, "upload_quota_mb": 0})
        self.upload()
        self.assertFalse(Document.objects.exists())

    def test_other_people_cannot_reach_a_file(self):
        a = tracking.track(self.alice, self.programme)
        self.upload()
        document = Document.objects.get()
        response = self.client.get(f"/app/documents/{document.pk}/download/")
        self.assertIn("attachment", response["Content-Disposition"])
        b"".join(response.streaming_content)
        response.close()
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(f"/app/documents/{document.pk}/download/").status_code, 404)
        self.assertEqual(self.client.post(f"/app/documents/{document.pk}/delete/").status_code, 404)
        mine = tracking.track(self.bob, self.programme)
        item = mine.items.get(name="Passport")
        self.assertIsNone(item.document)
        bad = self.client.post(f"/app/applications/{mine.pk}/checklist/",
                               {"attach": item.pk, f"document-{item.pk}": document.pk})
        self.assertEqual(bad.status_code, 404)
        self.assertNotContains(self.client.get("/app/documents/"), "passport.pdf")
        self.assertEqual(a.items.get(name="Passport").document, document)

    def test_deleting_removes_the_file_and_unticks(self):
        a = tracking.track(self.alice, self.programme)
        self.upload()
        path = Path(Document.objects.get().file.path)
        self.client.post(f"/app/documents/{Document.objects.get().pk}/delete/")
        self.assertFalse(path.exists())
        self.assertFalse(a.items.get(name="Passport").done)
        self.upload()
        path = Path(Document.objects.get().file.path)
        self.client.post("/app/delete-account/", {"password": "pw-for-tests-1"})
        self.assertFalse(path.exists())


class LookTests(Base):
    def test_default_theme_follows_the_admin(self):
        self.client.logout()
        self.assertContains(self.client.get("/"), 'data-theme="dark"')
        SiteConfig.objects.update_or_create(pk=1, defaults={"default_theme": "light"})
        self.assertContains(self.client.get("/"), 'data-theme="light"')

    def test_signed_out_pages_render(self):
        self.client.logout()
        for url, text in [("/", "How it works"), ("/login/", 'name="password"'), ("/signup/", 'name="password2"')]:
            self.assertContains(self.client.get(url), text)

    def test_no_third_party_assets(self):
        for name in ["static/app.css", "templates/base.html"]:
            self.assertNotIn("googleapis", Path(settings.BASE_DIR, name).read_text(encoding="utf-8"))


class PublicTests(Base):
    def setUp(self):
        super().setUp()
        reference.load(Destination, Scholarship)
        self.shared = Scholarship.objects.get(name="Stipendium Hungaricum")
        self.private = Scholarship.objects.create(owner=self.alice, name="Alice secret award", country="Japan")

    def test_anyone_can_read_and_private_rows_stay_hidden(self):
        self.client.logout()
        for url in ["/", "/scholarships/", f"/scholarships/{self.shared.pk}/", "/countries/", "/countries/canada/",
                    "/programmes/", "/check/", "/cost/", "/robots.txt", "/sitemap.xml"]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertNotContains(response, "Alice secret award")
        self.assertEqual(self.client.get(f"/scholarships/{self.private.pk}/").status_code, 404)

    def test_every_loaded_row_has_a_source_and_loading_twice_adds_nothing(self):
        for row in Destination.objects.all():
            self.assertTrue(row.source_url.startswith("https://") and row.checked_on, row.country)
        for row in Scholarship.objects.filter(owner=None):
            self.assertTrue(row.url.startswith("https://") and row.checked_on, row.name)
        self.assertEqual(reference.load(Destination, Scholarship), (0, 0))

    def test_free_check_and_cost(self):
        self.client.logout()
        found = self.client.get("/check/?level=bachelor").content.decode()
        self.assertIn("Stipendium Hungaricum", found)
        self.assertNotIn("Chevening", found)
        self.assertContains(self.client.get("/cost/?currency=usd&tuition=10000&living=500&years=2&one_off=1000"
                                            "&scholarship=4000"), "USD 25000")
        self.assertEqual(Profile.objects.count(), 0)

    def test_for_you_save_and_dates(self):
        self.profile(target_level="master", target_countries="Hungary")
        self.assertContains(self.client.get("/app/for-you/"), "Stipendium Hungaricum")
        self.client.post(f"/app/scholarships/{self.shared.pk}/save/")
        self.assertIn("Scholarship closes Stipendium Hungaricum",
                      self.client.get("/app/calendar.ics").content.decode())

    def test_new_data_is_private(self):
        task = Task.objects.create(owner=self.alice, title="Alice task")
        contact = Contact.objects.create(owner=self.alice, name="Dr Alice Referee")
        self.client.post("/app/visas/canada/", {"start": "1"})
        item = VisaItem.objects.filter(owner=self.alice).first()
        self.client.force_login(self.bob)
        self.assertEqual(self.client.post("/app/tasks/", {"toggle": task.pk}).status_code, 404)
        self.assertEqual(self.client.post("/app/tasks/", {"delete": task.pk}).status_code, 404)
        self.assertEqual(self.client.get(f"/app/contacts/{contact.pk}/").status_code, 404)
        self.assertEqual(self.client.post("/app/visas/canada/", {"item": item.pk}).status_code, 404)
        self.assertEqual(self.client.post(f"/app/scholarships/{self.private.pk}/save/").status_code, 404)
        for url in ["/app/tasks/", "/app/contacts/", "/app/visas/canada/", "/app/export/", "/app/calendar.ics"]:
            text = self.client.get(url).content.decode()
            self.assertNotIn("Alice", text, url)

    def test_reminders_only_to_confirmed_addresses_and_only_once(self):
        self.alice.email = "alice@example.org"
        self.alice.save()
        Task.objects.create(owner=self.alice, title="Book IELTS", due=timezone.localdate())
        profile = self.profile(email_reminders=True)
        with override_settings(EMAIL_ENABLED=True):
            call_command("send_reminders", stdout=open(os.devnull, "w"))
            self.assertEqual(len(mail.outbox), 0)
            self.client.post("/app/email/confirm/")
            link = mail.outbox.pop().body.split("/confirm/")[1].split("/")[0]
            self.client.get(f"/confirm/{link}/")
            profile.refresh_from_db()
            self.assertEqual(profile.confirmed_email, "alice@example.org")
            call_command("send_reminders", stdout=open(os.devnull, "w"))
            call_command("send_reminders", stdout=open(os.devnull, "w"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Book IELTS", mail.outbox[0].body)

    def test_conditions_in_words_are_never_called_a_match(self):
        self.profile(target_level="master")
        self.assertNotContains(self.client.get("/app/for-you/"), "You meet what is listed")
        self.assertContains(self.client.get("/app/for-you/"), "Read who can apply")


class ProxyTests(Base):
    def hammer(self, ip, times):
        for _ in range(times):
            status = self.client.post("/login/", {"username": "x", "password": "y"}, headers={"X-Real-IP": ip}).status_code
        return status

    def test_limits_are_per_visitor_only_behind_a_trusted_proxy(self):
        self.client.logout()
        with override_settings(TRUST_PROXY=True):
            self.assertEqual(self.hammer("203.0.113.1", 31), 429)
            self.assertEqual(self.hammer("203.0.113.2", 1), 200)
        cache.clear()
        with override_settings(TRUST_PROXY=False):  # a visitor cannot dodge the limit by forging the header
            self.hammer("203.0.113.3", 30)
            self.assertEqual(self.hammer("203.0.113.4", 1), 429)
