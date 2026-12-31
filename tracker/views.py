import hashlib
import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.messages.views import SuccessMessageMixin
from django.core.cache import cache
from django.db.models import Q
from django.forms.models import model_to_dict
from django.http import FileResponse, Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import ApplicationForm, OfferForm, ProfileForm, ProgrammeForm, ScholarshipForm, SignupForm
from .models import LEVELS, Application, ChecklistItem, Document, Profile, Programme, Scholarship, SiteConfig, StatementVersion
from .services import documents, fit, liveness, statements, tracking

CHECKS_PER_HOUR = 30
DRAFTS_PER_HOUR = 10


def _fingerprint() -> str:
    digest = hashlib.sha256()
    for name in ("app.css", "theme.js"):
        digest.update((settings.BASE_DIR / "static" / name).read_bytes())
    return digest.hexdigest()[:10]


ASSETS = _fingerprint()


def site(request):
    return {"site": SiteConfig.load(), "email_enabled": settings.EMAIL_ENABLED, "assets": ASSETS}


def stop(request, status: int, title: str, text: str):
    return render(request, "tracker/message.html", {"title": title, "text": text}, status=status)


def limited(key: str, limit: int, seconds: int = 3600) -> bool:
    cache.add(key, 0, seconds)
    return cache.incr(key) > limit


def profile_of(user) -> Profile:
    return Profile.objects.get_or_create(user=user)[0]


def mine(request, pk) -> Application:
    return get_object_or_404(Application.objects.select_related("programme"), pk=pk, owner=request.user)


def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "tracker/home.html")


def signup(request):
    if not SiteConfig.load().signup_open:
        return stop(request, 403, "Sign-up is closed", "New accounts are not being taken at the moment.")
    form = SignupForm(request.POST or None)
    if request.method == "POST":
        if limited(f"signup:{request.META.get('REMOTE_ADDR')}", 20):
            return stop(request, 429, "Too many tries", "Please wait an hour, then try again.")
        if form.is_valid():
            login(request, form.save())
            return redirect("profile")
    return render(request, "registration/signup.html", {"form": form})


class Login(auth_views.LoginView):
    def post(self, request, *args, **kwargs):
        if limited(f"login:{request.META.get('REMOTE_ADDR')}", 30, 900):
            return stop(request, 429, "Too many tries", "Please wait 15 minutes, then try again.")
        return super().post(request, *args, **kwargs)


class ChangePassword(SuccessMessageMixin, auth_views.PasswordChangeView):
    template_name = "registration/password_change.html"
    success_url = reverse_lazy("profile")
    success_message = "Your password is changed."

    def post(self, request, *args, **kwargs):
        if limited(f"password:{request.user.pk}", 10, 900):
            return stop(request, 429, "Too many tries", "Please wait 15 minutes, then try again.")
        return super().post(request, *args, **kwargs)


@login_required
def dashboard(request):
    apps = list(tracking.applications(request.user))
    counts = [(label, sum(1 for a in apps if a.status == value)) for value, label in Application.Status.choices]
    text, url = tracking.next_step(request.user, profile_of(request.user))
    events, soon = tracking.upcoming(request.user), SiteConfig.load().deadline_soon_days
    return render(request, "tracker/dashboard.html", {
        "apps": apps, "counts": counts, "step": text, "step_url": url,
        "events": events[:8], "soon": soon, "late": tracking.overdue(request.user),
        "closing": sum(1 for e in events if e["kind"] in ("Apply by", "Scholarship closes") and e["days"] <= soon),
        "sent": sum(1 for a in apps if a.applied_on or a.status in ("applied", "offer", "accepted", "rejected")),
        "offer_count": sum(1 for a in apps if a.status in ("offer", "accepted")),
    })


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=profile_of(request.user))
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Saved.")
        return redirect("profile")
    return render(request, "tracker/profile.html", {"form": form})


def _filtered(request, queryset, search_fields):
    q, country, level = (request.GET.get(k, "").strip() for k in ("q", "country", "level"))
    if q:
        match = Q()
        for name in search_fields:
            match |= Q(**{f"{name}__icontains": q})
        queryset = queryset.filter(match)
    if country:
        queryset = queryset.filter(country__iexact=country)
    if level:
        queryset = queryset.filter(level=level)
    return queryset, {"q": q, "country": country, "level": level}


@login_required
def programmes(request):
    base = Programme.visible_to(request.user)
    rows, chosen = _filtered(request, base, ["university", "name", "field", "city"])
    student = profile_of(request.user)
    tracked = dict(Application.objects.filter(owner=request.user).values_list("programme_id", "pk"))
    items = [{"p": p, "verdict": fit.verdict(fit.check_programme(student, p)), "tracked": tracked.get(p.pk)}
             for p in rows[:200]]
    return render(request, "tracker/programmes.html", {
        "items": items, "chosen": chosen, "levels": LEVELS,
        "countries": sorted(set(base.values_list("country", flat=True))),
    })


def _add(request, form_class, title, then):
    form = form_class(request.POST or None)
    if request.method == "POST" and form.is_valid():
        listing = form.save(commit=False)
        listing.owner = request.user  # a student's addition is private to them
        listing.save()
        return then(listing)
    return render(request, "tracker/add.html", {"form": form, "title": title, "button": "Add"})


OWN = {"programme": (Programme, ProgrammeForm, "programmes"),
       "scholarship": (Scholarship, ScholarshipForm, "public_scholarships")}


@login_required
def edit_listing(request, kind, pk):
    """Only what the person added themselves. Shared listings and other people's are simply not found."""
    model, form_class, _ = OWN[kind]
    listing = get_object_or_404(model, pk=pk, owner=request.user)
    old_url = listing.url
    form = form_class(request.POST or None, instance=listing)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        if saved.url != old_url:  # what was learned about the old page says nothing about the new one
            saved.page_state, saved.checked_at = "unknown", None
        saved.save()
        messages.success(request, "Saved.")
        if kind == "scholarship":
            return redirect("public_scholarship", saved.pk)
        application = Application.objects.filter(owner=request.user, programme=saved).first()
        return redirect("application", application.pk) if application else redirect("programmes")
    return render(request, "tracker/add.html", {
        "form": form, "title": f"Edit {listing}", "button": "Save changes",
        "delete_url": reverse(f"delete_{kind}", args=[listing.pk])})


@login_required
def delete_listing(request, kind, pk):
    model, _, after = OWN[kind]
    listing = get_object_or_404(model, pk=pk, owner=request.user)
    if request.method == "POST":
        listing.delete()
        messages.success(request, "Deleted.")
        return redirect(after)
    return render(request, "tracker/delete_listing.html", {
        "listing": listing, "kind": kind, "back": reverse(f"edit_{kind}", args=[listing.pk])})


@login_required
def add_programme(request):
    return _add(request, ProgrammeForm, "Add a programme",
                lambda p: redirect("application", tracking.track(request.user, p).pk))


@login_required
def add_scholarship(request):
    return _add(request, ScholarshipForm, "Add a scholarship", lambda s: redirect("public_scholarship", s.pk))


@login_required
@require_POST
def track(request, pk):
    programme = get_object_or_404(Programme.visible_to(request.user), pk=pk)
    return redirect("application", tracking.track(request.user, programme).pk)


@login_required
@require_POST
def check_page(request, kind, pk):
    model = {"programme": Programme, "scholarship": Scholarship}.get(kind)
    if model is None:
        return HttpResponse(status=404)
    listing = get_object_or_404(model.visible_to(request.user), pk=pk)
    if limited(f"check:{request.user.pk}", CHECKS_PER_HOUR):
        messages.error(request, "That is a lot of checks. Try again in an hour.")
    else:
        messages.info(request, {"open": "The page is up.", "closed": "The page is gone or says applications are closed.",
                                "unknown": "Could not tell. Open the page and look."}[liveness.check(listing)])
    back = request.POST.get("next", "")
    return redirect(back if back.startswith(("/app/", "/scholarships/")) else "dashboard")


@login_required
def application(request, pk):
    a = mine(request, pk)
    form = ApplicationForm(instance=a)
    offer_form = OfferForm(instance=a)
    if request.method == "POST":
        chosen = OfferForm if request.POST.get("form") == "offer" else ApplicationForm
        bound = chosen(request.POST, instance=a)
        if bound.is_valid():
            saved = bound.save(commit=False)
            if saved.status == Application.Status.APPLIED and not saved.applied_on:
                saved.applied_on = timezone.localdate()
            saved.save()
            messages.success(request, "Saved.")
            return redirect("application", pk)
        if chosen is OfferForm:
            offer_form = bound
        else:
            form = bound
    checks = fit.check_programme(profile_of(request.user), a.programme)
    return render(request, "tracker/application.html", {
        "a": a, "p": a.programme, "form": form, "offer_form": offer_form,
        "checks": checks, "verdict": fit.verdict(checks), "statement": a.statements.first(),
        "versions": a.statements.all(), "documents": request.user.documents.all(),
    })


@login_required
@require_POST
def checklist(request, pk):
    a = mine(request, pk)
    if request.POST.get("add", "").strip():
        ChecklistItem.objects.create(application=a, name=request.POST["add"].strip()[:120])
    elif request.POST.get("attach", "").isdigit():
        item = get_object_or_404(a.items, pk=request.POST["attach"])
        chosen = request.POST.get(f"document-{item.pk}", "")
        item.document = get_object_or_404(request.user.documents, pk=chosen) if chosen.isdigit() else None
        item.done = item.document is not None
        item.save(update_fields=["document", "done"])
    elif request.POST.get("item", "").isdigit():
        item = get_object_or_404(a.items, pk=request.POST["item"])
        item.done = not item.done
        item.save(update_fields=["done"])
    return redirect("application", pk)


@login_required
@require_POST
def remove_application(request, pk):
    mine(request, pk).delete()
    messages.success(request, "Removed from your list.")
    return redirect("dashboard")


@login_required
@require_POST
def statement(request, pk):
    a = mine(request, pk)
    student = profile_of(request.user)
    action = request.POST.get("action")
    if action == "outline":
        statements.save_version(a, statements.outline(student, a), "outline", student)
    elif action == "ai":
        if limited(f"draft:{request.user.pk}", DRAFTS_PER_HOUR):
            messages.error(request, "Draft limit reached. Try again in an hour.")
        else:
            try:
                statements.save_version(a, statements.ai_draft(student, a), "ai", student)
            except statements.DraftError as exc:
                messages.error(request, str(exc))
    elif action == "save":
        body = request.POST.get("body", "").replace("\r\n", "\n").strip()[:20000]
        latest = a.statements.first()
        if body and (not latest or latest.body != body):
            statements.save_version(a, body, "mine", student)
            messages.success(request, "Saved as a new version.")
    elif action == "approve":
        version = get_object_or_404(a.statements, pk=request.POST.get("version") or 0)
        version.approved_at = timezone.now()
        version.save(update_fields=["approved_at"])
    return redirect("application", pk)


@login_required
def statement_download(request, pk):
    version = get_object_or_404(StatementVersion, pk=pk, application__owner=request.user)
    if version.locked:
        return HttpResponseForbidden("Check the flagged claims and approve this version first.")
    response = HttpResponse(version.body, content_type="text/plain; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="statement-{version.pk}.txt"'
    return response


@login_required
def offers(request):
    return render(request, "tracker/offers.html", {"groups": tracking.offers(request.user)})


@login_required
def calendar(request):
    response = HttpResponse(tracking.calendar_ics(request.user), content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="edugo-tracker-dates.ics"'
    return response


@login_required
def export(request):
    user = request.user
    data = {
        "profile": model_to_dict(profile_of(user), exclude=["ai_key", "id", "user"]),
        "programmes_you_added": [model_to_dict(p) for p in Programme.objects.filter(owner=user)],
        "scholarships_you_added": [model_to_dict(s) for s in Scholarship.objects.filter(owner=user)],
        "applications": [{
            "programme": str(a.programme), **model_to_dict(a, exclude=["id", "owner", "programme"]),
            "checklist": [{"name": i.name, "done": i.done, "document": i.document.name if i.document else None}
                          for i in a.items.all()],
            "statements": [{"body": v.body, "source": v.source, "created_at": v.created_at} for v in a.statements.all()],
        } for a in tracking.applications(user)],
        "saved_scholarships": [{"name": x.scholarship.name, "applied": x.applied}
                               for x in user.saved_scholarships.select_related("scholarship")],
        "tasks": list(user.tasks.values("title", "due", "done")),
        "contacts": list(user.contacts.values("name", "role", "email", "state", "follow_up", "notes")),
        "visa_checklists": [{"country": i.destination.country, "item": i.name, "done": i.done}
                            for i in user.visa_items.select_related("destination")],
        "documents": [{"name": d.name, "kind": d.kind, "size": d.size, "uploaded_at": d.uploaded_at}
                      for d in user.documents.all()],
    }
    response = HttpResponse(json.dumps(data, default=str, indent=2), content_type="application/json")
    response["Content-Disposition"] = 'attachment; filename="edugo-tracker-my-data.json"'
    return response


@login_required
def delete_account(request):
    error = ""
    if request.method == "POST":
        if request.user.check_password(request.POST.get("password", "")):
            user = request.user
            logout(request)
            user.delete()
            return redirect("home")
        error = "That password is not right."
    return render(request, "tracker/delete_account.html", {"error": error})


UPLOADS_PER_HOUR = 40


@login_required
def my_documents(request):
    if request.method == "POST":
        upload = request.FILES.get("file")
        kind = request.POST.get("kind", "")
        kind = kind if kind in documents.kinds() else ""
        if limited(f"upload:{request.user.pk}", UPLOADS_PER_HOUR):
            messages.error(request, "That is a lot of uploads. Try again in an hour.")
        elif not upload:
            messages.error(request, "Choose a file first.")
        else:
            try:
                documents.add(request.user, upload, kind)
                messages.success(request, "Uploaded.")
                return redirect("documents")
            except documents.UploadError as exc:
                messages.error(request, str(exc))
    return render(request, "tracker/documents.html", {
        "documents": request.user.documents.all(), "kinds": documents.kinds(),
    })


@login_required
def document_download(request, pk):
    document = get_object_or_404(Document, pk=pk, owner=request.user)
    try:
        handle = document.file.open("rb")
    except FileNotFoundError as exc:
        raise Http404("The file is missing.") from exc
    return FileResponse(handle, as_attachment=True, filename=document.name)


@login_required
@require_POST
def document_delete(request, pk):
    document = get_object_or_404(Document, pk=pk, owner=request.user)
    document.items.update(done=False)
    document.delete()
    messages.success(request, "Deleted.")
    return redirect("documents")
