"""Country guides and scholarships collected from official pages (tracker/data).

Every row keeps its source link and the date it was checked. Loading adds what is missing and never
overwrites a row an admin has since edited.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from django.utils.text import slugify

DATA = Path(__file__).resolve().parent.parent / "data"
CHECKED_ON = dt.date(2026, 12, 17)


def refresh(scholarship_model) -> int:
    """Bring rows that were re-checked since the first load up to date, unless someone has edited them since."""
    changed = 0
    for row in json.loads((DATA / "scholarships.json").read_text(encoding="utf-8")):
        if "checked_on" not in row:
            continue
        current = scholarship_model.objects.filter(owner=None, name=row["name"], checked_on=CHECKED_ON).first()
        if not current or (current.deadline and str(current.deadline) != row.get("deadline")):
            continue
        for key, value in row.items():
            setattr(current, key, value)
        current.save()
        changed += 1
    return changed


def load(destination_model, scholarship_model) -> tuple[int, int]:
    added_destinations = added_scholarships = 0
    for row in json.loads((DATA / "destinations.json").read_text(encoding="utf-8")):
        values = {**row, "steps": "\n".join(row["steps"]), "documents": "\n".join(row["documents"]),
                  "checked_on": CHECKED_ON}
        _, created = destination_model.objects.get_or_create(slug=slugify(row["country"]), defaults=values)
        added_destinations += created
    for row in json.loads((DATA / "scholarships.json").read_text(encoding="utf-8")):
        # An older migration loads with an older model, so only pass the fields that model has.
        known = {f.name for f in scholarship_model._meta.get_fields()}
        values = {k: v for k, v in {"checked_on": CHECKED_ON, **row}.items() if k in known}
        name = values.pop("name")
        _, created = scholarship_model.objects.get_or_create(owner=None, name=name, defaults=values)
        added_scholarships += created
    return added_destinations, added_scholarships
