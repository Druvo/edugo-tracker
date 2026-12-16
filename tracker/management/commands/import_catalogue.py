"""Add shared programmes or scholarships from a CSV whose headers are the field names."""
import csv

from django.core.management.base import BaseCommand, CommandError

from tracker.forms import ProgrammeForm, ScholarshipForm


class Command(BaseCommand):
    help = "import_catalogue programmes|scholarships file.csv"

    def add_arguments(self, parser):
        parser.add_argument("kind", choices=["programmes", "scholarships"])
        parser.add_argument("path")

    def handle(self, kind, path, **options):
        form_class = ProgrammeForm if kind == "programmes" else ScholarshipForm
        added = skipped = 0
        try:
            handle = open(path, newline="", encoding="utf-8-sig")
        except OSError as exc:
            raise CommandError(str(exc)) from exc
        with handle:
            for number, row in enumerate(csv.DictReader(handle), start=2):
                row = {k: (v or "").strip() for k, v in row.items() if k}
                row.setdefault("gpa_scale", "4")
                form = form_class(row)
                if not form.is_valid():
                    self.stderr.write(f"Line {number}: {form.errors.as_text()}")
                    skipped += 1
                    continue
                keys = ["name", "university"] if kind == "programmes" else ["name", "provider"]
                existing = form_class.Meta.model.objects.filter(owner=None, **{k: form.cleaned_data[k] for k in keys})
                if existing.exists():
                    skipped += 1
                    continue
                form.save()
                added += 1
        self.stdout.write(f"Added {added}, skipped {skipped}.")
