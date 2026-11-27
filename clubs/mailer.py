"""Every email the app sends. One layout (templates/emails/message.*), one function per message.

Transactional emails (codes, confirmations, decisions about you) always send. Event announcements,
reminders and club suggestions honour the user's preferences and link back to the profile page.
"""
import logging
from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.dateformat import format as date_format

from . import services

logger = logging.getLogger(__name__)


def link(path):
    return settings.SITE_URL.rstrip("/") + path


def when(dt):
    return date_format(timezone.localtime(dt), "l j F Y, H:i")


def build(to, subject, *, heading, paragraphs=(), code=None, details=(), items=(), button=None, outro=None,
          preferences=False, accent="#1c3fd8", attachments=()):
    context = {
        "heading": heading, "paragraphs": paragraphs, "code": code, "details": details, "items": items,
        "button": button, "outro": outro, "accent": accent,
        "preferences_url": link(reverse("profile") + "#preferences") if preferences else None,
        "site_url": settings.SITE_URL,
    }
    message = EmailMultiAlternatives(subject, render_to_string("emails/message.txt", context), settings.DEFAULT_FROM_EMAIL, [to])
    message.attach_alternative(render_to_string("emails/message.html", context), "text/html")
    for name, content, mime in attachments:
        message.attach(name, content, mime)
    return message


def deliver(messages):
    """Send over a single connection. A mail failure is logged and never breaks the user's action."""
    messages = [m for m in messages if m]
    if not messages:
        return 0
    try:
        return get_connection().send_messages(messages)
    except Exception:
        logger.exception("Email delivery failed")
        return 0


def _first(user):
    return user.first_name or user.username


# --- Codes (errors propagate so the caller can tell the user) ---------------------
def send_otp(email, code, purpose):
    what = "confirm your new email address" if purpose == "email_change" else "confirm your email address"
    build(email, f"{code} is your ClubHub code", heading="Your confirmation code",
          paragraphs=[f"Use this code to {what}. It is valid for 5 minutes."], code=code,
          outro="If you did not ask for this, you can ignore this email. Nobody can use the code without your inbox.").send()


# --- Account ------------------------------------------------------------------------
def welcome(user):
    clubs = services.suggested_clubs(user, 3, fill=False)
    items = [{"title": c.name, "subtitle": f"{c.get_category_display()}, {c.members_total} member{'s' if c.members_total != 1 else ''}",
              "url": link(c.get_absolute_url())} for c in clubs]
    paragraphs = ["Your account is ready. Join clubs, reserve places at events and keep everything in one dashboard."]
    if items:
        paragraphs.append("Based on your interests, these clubs are worth a look:")
    deliver([build(user.email, "Welcome to ClubHub", heading=f"Welcome, {_first(user)}", paragraphs=paragraphs, items=items,
                   button=("Open your dashboard", link(reverse("dashboard"))), accent="#ffc72c")])


def email_changed_notice(old_email, new_email, user):
    deliver([build(old_email, "Your ClubHub email address was changed", heading="Email address changed",
                   paragraphs=[f"The email on your ClubHub account was changed to {new_email}.",
                               "If this was not you, reset your password straight away."],
                   button=("Reset password", link(reverse("password_reset"))), accent="#cf3f1a")])


def account_deleted(email):
    deliver([build(email, "Your ClubHub account has been permanently deleted",
                   heading="Account permanently deleted",
                   paragraphs=["Your ClubHub account has been permanently deleted as requested.",
                               "You have been signed out. If you did not request this, contact the ClubHub team."],
                   accent="#cf3f1a")])


# --- Clubs ----------------------------------------------------------------------------
def join_request_sent(membership):
    club = membership.club
    deliver([build(membership.user.email, f"Request sent to {club.name}", heading="Join request sent",
                   paragraphs=[f"We have passed your request to {club.leader.display_name}, who leads {club.name}.",
                               "You will get an email as soon as they decide."],
                   button=("View the club", link(club.get_absolute_url())))])


def join_request_received(membership):
    club, user = membership.club, membership.user
    deliver([build(club.leader.email, f"New join request for {club.name}", heading="Someone wants to join",
                   paragraphs=[f"{user.display_name} asked to join {club.name}."],
                   button=("Review requests", link(reverse("club_members", args=[club.pk]))), accent="#ffc72c")])


def membership_decision(user, club, outcome):
    texts = {
        "approved": ("You are in", f"Welcome to {club.name}", [f"{club.leader.display_name} approved your request. You are now a member of {club.name}."], "#0e7a50"),
        "declined": ("Request not approved", f"Update on {club.name}", [f"{club.leader.display_name} was not able to approve your request to join {club.name} this time.", "There are plenty of other clubs to explore."], "#1c3fd8"),
        "removed": ("Membership ended", f"You were removed from {club.name}", [f"{club.leader.display_name} removed you from {club.name}.", "If you think this is a mistake, contact the club leader."], "#cf3f1a"),
    }
    heading, subject, paragraphs, accent = texts[outcome]
    target = club.get_absolute_url() if outcome == "approved" else reverse("club_list")
    label = "Visit the club" if outcome == "approved" else "Browse clubs"
    deliver([build(user.email, subject, heading=heading, paragraphs=paragraphs, button=(label, link(target)), accent=accent)])


def leave_request_sent(membership):
    club = membership.club
    deliver([build(membership.user.email, f"Leave request sent to {club.name}", heading="Leave request sent",
                   paragraphs=[f"You asked to leave {club.name}. The club leader will review it, and you stay a member until they decide."],
                   button=("View the club", link(club.get_absolute_url())))])


def leave_request_received(membership):
    club, user = membership.club, membership.user
    details = [("Member", user.display_name)] + ([("Reason", membership.leave_reason)] if membership.leave_reason else [])
    deliver([build(club.leader.email, f"Leave request for {club.name}", heading="A member asked to leave",
                   paragraphs=[f"{user.display_name} asked to leave {club.name}."], details=details,
                   button=("Review the request", link(reverse("club_members", args=[club.pk]))), accent="#ffc72c")])


def leave_decision(user, club, approved):
    if approved:
        build_args = dict(heading="Leave request approved", paragraphs=[f"You are no longer a member of {club.name}. You are welcome to join again any time."],
                          button=("Browse clubs", link(reverse("club_list"))))
    else:
        build_args = dict(heading="You are staying", paragraphs=[f"{club.leader.display_name} kept you in {club.name}. If you still want to leave, talk to them directly."],
                          button=("Visit the club", link(club.get_absolute_url())))
    deliver([build(user.email, f"Your request to leave {club.name}", **build_args)])


def club_suggestions(user, clubs):
    items = [{"title": c.name, "subtitle": f"{c.get_category_display()}, {c.members_total} member{'s' if c.members_total != 1 else ''}",
              "url": link(c.get_absolute_url())} for c in clubs]
    deliver([build(user.email, "Clubs picked for you", heading="Clubs you might like",
                   paragraphs=[f"Hi {_first(user)}, these clubs match the interests you chose."], items=items,
                   button=("Browse all clubs", link(reverse("club_list"))), preferences=True, accent="#6b2fa0")])


# --- Events -----------------------------------------------------------------------------
def _event_details(event):
    return [("When", when(event.starts_at)), ("Where", event.venue), ("Hosted by", event.club.name)]


def new_event(event):
    members, interested = services.event_audience(event)
    url = link(event.get_absolute_url())
    messages = [build(u.email, f"New event: {event.title}", heading=event.title,
                      paragraphs=[f"{event.club.name} just posted an event."], details=_event_details(event),
                      button=("See the event", url), preferences=True) for u in members]
    messages += [build(u.email, f"{event.club.get_category_display()} event: {event.title}", heading=event.title,
                       paragraphs=[f"{event.club.name} just posted an event in a category you follow ({event.club.get_category_display()})."],
                       details=_event_details(event), button=("See the event", url), preferences=True, accent="#6b2fa0") for u in interested]
    return deliver(messages)


def rsvp_confirmation(user, event):
    ics = ("clubhub-event.ics", services.build_ics(event), "text/calendar")
    deliver([build(user.email, f"You are registered: {event.title}", heading="You are registered",
                   paragraphs=[f"Your place at {event.title} is reserved.", "The attached calendar file adds it to your calendar."],
                   details=_event_details(event), button=("View the event", link(event.get_absolute_url())),
                   attachments=[ics], accent="#0e7a50")])


def event_updated(event, registrants):
    deliver([build(u.email, f"Update: {event.title}", heading="Event details changed",
                   paragraphs=[f"{event.club.name} changed the details of {event.title}. Please check the new time and place."],
                   details=_event_details(event), button=("View the event", link(event.get_absolute_url())), accent="#ffc72c",
                   attachments=[("clubhub-event.ics", services.build_ics(event), "text/calendar")]) for u in registrants])


def event_cancelled(event, registrants):
    deliver([build(u.email, f"Cancelled: {event.title}", heading="Event cancelled",
                   paragraphs=[f"{event.club.name} cancelled {event.title}. Your registration is no longer needed."],
                   details=_event_details(event), button=("Find other events", link(reverse("event_list"))), accent="#cf3f1a") for u in registrants])


def event_reminder(event, registrants):
    return deliver([build(u.email, f"Tomorrow: {event.title}", heading="Coming up soon",
                          paragraphs=[f"A reminder that you are registered for {event.title}."], details=_event_details(event),
                          button=("View the event", link(event.get_absolute_url())), preferences=True) for u in registrants])
