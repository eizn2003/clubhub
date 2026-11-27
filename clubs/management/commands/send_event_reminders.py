from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from clubs import mailer
from clubs.models import Event


class Command(BaseCommand):
    help = "Email a reminder to everyone registered for an event that starts within 24 hours. Safe to run hourly; each event is reminded once."

    def handle(self, *args, **options):
        now = timezone.now()
        events = Event.objects.filter(
            is_cancelled=False, reminder_sent_at__isnull=True, starts_at__gt=now, starts_at__lte=now + timedelta(hours=24)
        ).select_related("club")
        sent = 0
        for event in events:
            people = [
                r.user for r in event.rsvps.select_related("user")
                if r.user.notify_reminders and r.user.email_verified and r.user.is_active
            ]
            sent += mailer.event_reminder(event, people)
            event.reminder_sent_at = now
            event.save(update_fields=["reminder_sent_at"])
        self.stdout.write(f"Reminders sent: {sent}")
