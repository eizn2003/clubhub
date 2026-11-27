from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from clubs import mailer, services
from clubs.models import User


class Command(BaseCommand):
    help = "Email each opted-in user clubs that match their interests. At most one email per user per week; run weekly."

    def handle(self, *args, **options):
        now = timezone.now()
        users = User.objects.filter(notify_suggestions=True, email_verified=True, onboarded=True, is_active=True).filter(
            Q(suggestions_sent_at__isnull=True) | Q(suggestions_sent_at__lte=now - timedelta(days=7))
        )
        sent = 0
        for user in users:
            clubs = services.suggested_clubs(user, 3, fill=False)
            if not clubs:
                continue
            mailer.club_suggestions(user, clubs)
            user.suggestions_sent_at = now
            user.save(update_fields=["suggestions_sent_at"])
            sent += 1
        self.stdout.write(f"Suggestion emails sent: {sent}")
