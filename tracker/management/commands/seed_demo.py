"""Clearly fictional sample data, for trying the app. Never run this on a real site."""
import datetime as dt

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from tracker.models import Programme, Scholarship


class Command(BaseCommand):
    help = "Add fictional demo programmes and scholarships."

    def handle(self, *args, **options):
        today = timezone.localdate()
        rows = [
            ("Example University (demo)", "MSc Computer Science", "Canada", "CAD", 24000, 3.0, 6.5, 75),
            ("Sample Institute of Technology (demo)", "MSc Data Science", "Germany", "EUR", 3000, 3.2, 6.5, 120),
            ("Placeholder College (demo)", "MSc Software Engineering", "Malaysia", "MYR", 32000, 2.75, 6.0, 20),
        ]
        for university, name, country, currency, fee, gpa, ielts, days in rows:
            Programme.objects.get_or_create(owner=None, university=university, name=name, defaults={
                "country": country, "level": "master", "field": "Computer Science", "currency": currency,
                "tuition_per_year": fee, "min_gpa": gpa, "min_ielts": ielts,
                "deadline": today + dt.timedelta(days=days), "notes": "Demo data. Not a real programme."})
        Scholarship.objects.get_or_create(owner=None, name="Demo Merit Award", defaults={
            "provider": "Example University (demo)", "country": "Canada", "levels": "master", "currency": "CAD",
            "amount": 8000, "min_gpa": 3.5, "deadline": today + dt.timedelta(days=60),
            "notes": "Demo data. Not a real scholarship."})
        # A sign-in for local trying-out only (also why this command must never run on a real site).
        if not get_user_model().objects.filter(username="demo").exists():
            get_user_model().objects.create_user("demo", password="demo-local-only-1")
        self.stdout.write("Demo data added. Sign in as demo / demo-local-only-1.")
