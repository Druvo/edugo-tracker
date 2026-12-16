"""Is the official page still there, and does it say applications are closed?"""
from __future__ import annotations

from django.utils import timezone

from . import netguard

CLOSED_PHRASES = (
    "applications are closed", "applications are now closed", "application is now closed", "applications have closed",
    "no longer accepting applications", "this programme is no longer offered", "this program is no longer offered",
)


def check_url(url: str) -> str:
    """'open', 'closed' or 'unknown'. A site that blocks or fails is unknown, never closed."""
    if not url:
        return "unknown"
    try:
        response = netguard.safe_get(url, timeout=15)
    except netguard.FetchError:
        return "unknown"
    if response.status_code in (404, 410):
        return "closed"
    if response.status_code != 200:
        return "unknown"
    text = " ".join(response.text[: netguard.MAX_BYTES].lower().split())
    return "closed" if any(p in text for p in CLOSED_PHRASES) else "open"


def check(listing) -> str:
    listing.page_state = check_url(listing.url)
    listing.checked_at = timezone.now()
    listing.save(update_fields=["page_state", "checked_at"])
    return listing.page_state
