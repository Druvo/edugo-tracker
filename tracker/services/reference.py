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


def load(destination_model, scholarship_model) -> tuple[int, int]:
    added_destinations = added_scholarships = 0
    for row in json.loads((DATA / "destinations.json").read_text(encoding="utf-8")):
        values = {**row, "steps": "\n".join(row["steps"]), "documents": "\n".join(row["documents"]),
                  "checked_on": CHECKED_ON}
        _, created = destination_model.objects.get_or_create(slug=slugify(row["country"]), defaults=values)
        added_destinations += created
    for row in json.loads((DATA / "scholarships.json").read_text(encoding="utf-8")):
        values = {**row, "checked_on": CHECKED_ON}
        name = values.pop("name")
        _, created = scholarship_model.objects.get_or_create(owner=None, name=name, defaults=values)
        added_scholarships += created
    return added_destinations, added_scholarships
