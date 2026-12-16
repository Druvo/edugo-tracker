from django.core.management.base import BaseCommand

from tracker.models import Programme, Scholarship
from tracker.services import liveness


class Command(BaseCommand):
    help = "Check whether each listed official page is still up."

    def handle(self, *args, **options):
        for model in (Programme, Scholarship):
            for listing in model.objects.exclude(url="").iterator():
                self.stdout.write(f"{liveness.check(listing):8} {listing}")
