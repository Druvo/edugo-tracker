from __future__ import annotations

import datetime as dt

from django.db.models import Q
from django.utils import timezone

from ..models import Application, ChecklistItem, DocumentTemplate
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
    """Dates still ahead: application deadlines (until applied) and offer reply dates."""
    today = today or timezone.localdate()
    events = []
    for a in applications(user):
        if a.status in Application.OPEN_STATUSES and a.deadline and a.deadline >= today:
            events.append({"date": a.deadline, "kind": "Apply by", "application": a})
        if a.status == Application.Status.OFFER and a.reply_by and a.reply_by >= today:
            events.append({"date": a.reply_by, "kind": "Reply to offer by", "application": a})
    for e in events:
        e["days"] = (e["date"] - today).days
    return sorted(events, key=lambda e: e["date"])


def next_step(user, profile) -> tuple[str, str]:
    """(text, url name or application id path) for the one thing to do now."""
    if not (profile.target_level and profile.field and profile.gpa is not None):
        return "Tell us what you want to study and your results.", "/app/profile/"
    mine = list(applications(user))
    if not mine:
        return "Shortlist your first programme.", "/app/programmes/"
    for event in upcoming(user):
        a = event["application"]
        return f"{event['kind']} {event['date']:%d %b}: {a.programme.university}.", f"/app/applications/{a.pk}/"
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
        a = e["application"]
        lines += ["BEGIN:VEVENT", f"UID:{a.pk}-{e['date']:%Y%m%d}-{e['kind'][0]}@edugo-tracker", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{e['date']:%Y%m%d}",
                  f"SUMMARY:{esc(e['kind'] + ' ' + a.programme.university + ': ' + a.programme.name)}", "END:VEVENT"]
    return "\r\n".join(lines + ["END:VCALENDAR", ""])
