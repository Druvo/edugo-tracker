"""Email each person their dates for the next week. Run once a day. Each date is mentioned once."""
from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand

from tracker.models import Profile, ReminderSent
from tracker.services import tracking


class Command(BaseCommand):
    help = "Send deadline reminders (needs a mail server)."

    def handle(self, *args, **options):
        if not settings.EMAIL_ENABLED:
            self.stdout.write("Email is not set up; nothing sent.")
            return
        sent = 0
        for profile in Profile.objects.filter(email_reminders=True, user__is_active=True).select_related("user"):
            user = profile.user
            if not user.email or profile.confirmed_email != user.email:
                continue  # only ever to an address its owner confirmed
            told = set(ReminderSent.objects.filter(owner=user).values_list("key", flat=True))
            due = [(f"{e['key']}-{e['date']}", e) for e in tracking.upcoming(user) if e["days"] <= 7]
            due = [(key, e) for key, e in due if key not in told]
            if not due:
                continue
            lines = [f"{e['date']:%d %b}: {e['kind']} {e['what']}" for _, e in due]
            try:
                send_mail("Your dates this week", "\n".join(lines), None, [user.email])
            except OSError as exc:  # one failed send must not stop the others
                self.stderr.write(f"Could not send to user {user.pk}: {exc.__class__.__name__}")
                continue
            ReminderSent.objects.bulk_create([ReminderSent(owner=user, key=key) for key, _ in due])
            sent += 1
        self.stdout.write(f"Sent {sent} reminder(s).")
