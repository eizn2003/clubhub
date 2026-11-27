"""Logic shared by views, emails and management commands."""
from datetime import timedelta, timezone as dt_timezone

from django.db.models import Count, Q
from django.utils import timezone

from .models import Club, Membership, User


def suggested_clubs(user, limit=3, fill=False):
    """Clubs the user has not joined, matching their interests. With fill=True, top up with popular clubs."""
    taken = Membership.objects.filter(user=user).values("club_id")
    base = (
        Club.objects.exclude(pk__in=taken)
        .exclude(leader=user)
        .annotate(members_total=Count("memberships", filter=Q(memberships__status=Membership.APPROVED)))
        .order_by("-members_total", "name")
    )
    clubs = list(base.filter(category__in=user.interests)[:limit]) if user.interests else []
    if fill and len(clubs) < limit:
        chosen = {c.pk for c in clubs}
        clubs += list(base.exclude(pk__in=chosen)[: limit - len(clubs)])
    return clubs


def event_audience(event):
    """(members, interested) who should hear about a new event. Both honour the notify_events preference."""
    club = event.club
    candidates = User.objects.filter(notify_events=True, email_verified=True, is_active=True).exclude(pk=club.leader_id)
    member_ids = set(
        Membership.objects.filter(club=club, status=Membership.APPROVED).values_list("user_id", flat=True)
    )
    members = [u for u in candidates.filter(pk__in=member_ids)]
    interested = [u for u in candidates.exclude(pk__in=member_ids) if club.category in (u.interests or [])]
    return members, interested


def ics_escape(text):
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")


def build_ics(event, hours=2):
    """A minimal iCalendar file so people can add an event to any calendar app."""
    stamp = lambda dt: dt.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ClubHub//Events//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:event-{event.pk}@clubhub",
        f"DTSTAMP:{stamp(timezone.now())}",
        f"DTSTART:{stamp(event.starts_at)}",
        f"DTEND:{stamp(event.starts_at + timedelta(hours=hours))}",
        f"SUMMARY:{ics_escape(event.title)}",
        f"LOCATION:{ics_escape(event.venue)}",
        f"DESCRIPTION:{ics_escape(event.description[:500])}",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"


def mask_email(email):
    local, _, domain = email.partition("@")
    return f"{local[:1]}{'*' * max(len(local) - 1, 2)}@{domain}"
