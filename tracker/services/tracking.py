from __future__ import annotations

import datetime as dt

from django.db.models import Q
from django.utils import timezone

from ..models import Application, ChecklistItem, Contact, DocumentTemplate, SavedScholarship, Task
from . import documents


def track(user, programme) -> Application:
    application, created = Application.objects.get_or_create(owner=user, programme=programme)
    if created:
        templates = DocumentTemplate.objects.filter(Q(level="") | Q(level=programme.level)).filter(
            Q(country="") | Q(country__iexact=programme.country))
        ChecklistItem.objects.bulk_create([ChecklistItem(application=application, name=t.name) for t in templates])
        documents.fill(application)
    return application


def applications(user):
    return (Application.objects.filter(owner=user).select_related("programme").prefetch_related("items__document"))


def upcoming(user, today: dt.date | None = None):
    """Every date still ahead: applications, offers, saved scholarships, tasks and follow-ups."""
    return [e for e in dated(user, today) if e["days"] >= 0]


def overdue(user, today: dt.date | None = None):
    """Dates that passed with the thing still not done. A missed scholarship drops off after a month."""
    return [e for e in dated(user, today) if e["days"] < 0 and (e["kind"] != "Scholarship closes" or e["days"] >= -30)]


def dated(user, today: dt.date | None = None):
    """Every dated item that is still open, past or future."""
    today = today or timezone.localdate()
    events = []

    def add(date, kind, what, url, key):
        if date:
            events.append({"date": date, "kind": kind, "what": what, "url": url, "key": key,
                           "days": (date - today).days})

    for a in applications(user):
        url = f"/app/applications/{a.pk}/"
        if a.status in Application.OPEN_STATUSES:
            add(a.deadline, "Apply by", a.programme.university, url, f"apply-{a.pk}")
        if a.status == Application.Status.OFFER:
            add(a.reply_by, "Reply to offer by", a.programme.university, url, f"reply-{a.pk}")
    for saved in SavedScholarship.objects.filter(owner=user, applied=False).select_related("scholarship"):
        s = saved.scholarship
        add(s.deadline, "Scholarship closes", s.name, f"/scholarships/{s.pk}/", f"scholarship-{s.pk}")
    for task in Task.objects.filter(owner=user, done=False):
        add(task.due, "To do", task.title, "/app/tasks/", f"task-{task.pk}")
    for contact in Contact.objects.filter(owner=user).exclude(state__in=["done", "declined"]):
        add(contact.follow_up, "Follow up with", contact.name, "/app/contacts/", f"contact-{contact.pk}")
    return sorted(events, key=lambda e: (e["date"], e["key"]))


def next_step(user, profile) -> tuple[str, str]:
    """(text, link) for the one thing to do now."""
    if not (profile.target_level and profile.field and profile.gpa is not None):
        return "Tell us what you want to study and your results.", "/app/profile/"
    for event in overdue(user):
        return f"Overdue since {event['date']:%d %b}: {event['kind'].lower()} {event['what']}.", event["url"]
    for event in upcoming(user):
        return f"{event['kind']} {event['date']:%d %b}: {event['what']}.", event["url"]
    mine = list(applications(user))
    if not mine:
        return "See what fits you and shortlist your first programme.", "/app/for-you/"
    return "Add a deadline to one of your applications.", f"/app/applications/{mine[0].pk}/"


def offers(user):
    """Offers with the yearly cost left to pay, grouped by currency (never converted)."""
    groups: dict[str, list] = {}
    for a in applications(user).filter(status__in=[Application.Status.OFFER, Application.Status.ACCEPTED]):
        tuition = a.offer_tuition if a.offer_tuition is not None else a.programme.tuition_per_year
        net = None
        if tuition is not None and a.living_cost is not None:
            net = max(tuition - (a.offer_scholarship or 0), 0) + a.living_cost
        groups.setdefault(a.programme.currency.upper() or "?", []).append({"application": a, "tuition": tuition, "net": net})
    for rows in groups.values():
        rows.sort(key=lambda r: (r["net"] is None, r["net"] or 0))
    return groups


def calendar_ics(user) -> str:
    def esc(text):
        return str(text).replace("\\", "\\\\").replace(";", "\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")

    stamp = timezone.now().astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//EduGo Tracker//EN"]
    for e in upcoming(user):
        lines += ["BEGIN:VEVENT", f"UID:{e['key']}-{e['date']:%Y%m%d}@edugo-tracker", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{e['date']:%Y%m%d}",
                  f"SUMMARY:{esc(e['kind'] + ' ' + e['what'])}", "END:VEVENT"]
    return "\r\n".join(lines + ["END:VCALENDAR", ""])
