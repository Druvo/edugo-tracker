"""Plain functions behind the MCP tools. Every one is limited to the account named in ADMITPATH_USER."""
import os

from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import Application, Profile
from .services import fit, tracking


def _owner():
    return get_user_model().objects.get(username=os.environ.get("ADMITPATH_USER", ""), is_active=True)


def list_applications() -> list[dict]:
    """Your applications with status and deadline."""
    return [{"id": a.pk, "university": a.programme.university, "programme": a.programme.name,
             "status": a.status, "deadline": str(a.deadline or "")} for a in tracking.applications(_owner())]


def upcoming_dates() -> list[dict]:
    """Deadlines and offer reply dates still ahead."""
    return [{"date": str(e["date"]), "what": e["kind"], "application_id": e["application"].pk}
            for e in tracking.upcoming(_owner())]


def check_requirements(application_id: int) -> list[dict]:
    """Which listed requirements you meet, miss, or cannot be told."""
    owner = _owner()
    application = Application.objects.select_related("programme").get(pk=application_id, owner=owner)
    return fit.check_programme(Profile.objects.get_or_create(user=owner)[0], application.programme)


def add_note(application_id: int, note: str) -> str:
    """Add a dated line to an application's notes."""
    application = Application.objects.get(pk=application_id, owner=_owner())
    application.notes = f"{application.notes}\n{timezone.localdate()}: {note.strip()[:1000]}".strip()[:8000]
    application.save(update_fields=["notes"])
    return "Saved."
