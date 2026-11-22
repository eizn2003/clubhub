from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import ClubForm, EventForm, RegisterForm
from .models import RSVP, Club, Event, Membership


def _led_club_or_404(request, pk):
    """Return the club only if the current user leads it."""
    return get_object_or_404(Club, pk=pk, leader=request.user)


def _with_counts(events):
    """Annotate events with registration totals so templates need no per-event queries."""
    return events.select_related("club").annotate(rsvp_total=Count("rsvps"))


def _leader_only(request):
    if not request.user.is_leader:
        messages.error(request, "Only club leaders can do that.")
        return False
    return True


# --- Landing ----------------------------------------------------------------
def home(request):
    base = Event.objects.filter(starts_at__gte=timezone.now(), is_cancelled=False)
    upcoming = list(_with_counts(base)[:5])
    board = upcoming[:3]
    clubs = (
        Club.objects.select_related("leader")
        .annotate(members_total=Count("memberships", filter=Q(memberships__status=Membership.APPROVED)))
        .order_by("-members_total", "name")[:6]
    )
    stats = {
        "clubs": Club.objects.count(),
        "members": Membership.objects.filter(status=Membership.APPROVED).count(),
        "events": base.count(),
    }
    return render(
        request,
        "clubs/home.html",
        {
            "upcoming": upcoming,
            "board": board,
            "board_fill": [(len(board) + i) % 5 for i in range(3 - len(board))],
            "clubs": clubs,
            "stats": stats,
        },
    )


# --- Accounts ---------------------------------------------------------------
def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Your account has been created.")
        return redirect("dashboard")
    return render(request, "registration/register.html", {"form": form})


@login_required
def dashboard(request):
    now = timezone.now()
    memberships = request.user.memberships.select_related("club")
    registered = _with_counts(
        Event.objects.filter(pk__in=request.user.rsvps.values("event"), starts_at__gte=now, is_cancelled=False)
    )
    led_clubs = list(
        request.user.led_clubs.annotate(
            pending_total=Count("memberships", filter=Q(memberships__status=Membership.PENDING)),
            members_total=Count("memberships", filter=Q(memberships__status=Membership.APPROVED)),
        )
    )
    led_events = _with_counts(Event.objects.filter(club__leader=request.user, starts_at__gte=now, is_cancelled=False))
    joined = sum(1 for m in memberships if m.status == Membership.APPROVED)
    waiting = sum(1 for m in memberships if m.status == Membership.PENDING)
    if request.user.is_leader:
        pending_total = sum(c.pending_total for c in led_clubs)
        stats = [
            {"value": len(led_clubs), "label": "Clubs you lead"},
            {"value": sum(c.members_total for c in led_clubs), "label": "Members across your clubs"},
            {"value": pending_total, "label": "Requests to review", "alert": pending_total > 0},
            {"value": len(led_events), "label": "Upcoming events"},
        ]
    else:
        stats = [
            {"value": joined, "label": "Clubs joined"},
            {"value": waiting, "label": "Requests waiting"},
            {"value": len(registered), "label": "Events registered"},
        ]
    return render(
        request,
        "clubs/dashboard.html",
        {"memberships": memberships, "registered": registered, "led_clubs": led_clubs, "led_events": led_events, "stats": stats},
    )


# --- Clubs ------------------------------------------------------------------
def club_list(request):
    clubs = Club.objects.select_related("leader").annotate(
        members_total=Count("memberships", filter=Q(memberships__status=Membership.APPROVED))
    )
    q = request.GET.get("q", "").strip()
    category = request.GET.get("category", "")
    if q:
        clubs = clubs.filter(Q(name__icontains=q) | Q(description__icontains=q))
    if category in dict(Club.CATEGORY_CHOICES):
        clubs = clubs.filter(category=category)
    return render(
        request,
        "clubs/club_list.html",
        {"clubs": clubs, "q": q, "category": category, "categories": Club.CATEGORY_CHOICES},
    )


def club_detail(request, pk):
    club = get_object_or_404(Club.objects.select_related("leader"), pk=pk)
    membership = None
    if request.user.is_authenticated:
        membership = Membership.objects.filter(user=request.user, club=club).first()
    events = _with_counts(club.events.filter(starts_at__gte=timezone.now(), is_cancelled=False))
    is_club_leader = request.user.is_authenticated and club.leader_id == request.user.id
    pending_count = club.memberships.filter(status=Membership.PENDING).count() if is_club_leader else 0
    return render(
        request,
        "clubs/club_detail.html",
        {
            "club": club,
            "membership": membership,
            "events": events,
            "is_club_leader": is_club_leader,
            "pending_count": pending_count,
        },
    )


@login_required
def club_create(request):
    if not _leader_only(request):
        return redirect("club_list")
    form = ClubForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        club = form.save(commit=False)
        club.leader = request.user
        club.save()
        messages.success(request, "Club created.")
        return redirect(club)
    return render(request, "clubs/form.html", {"form": form, "title": "Create a club", "submit": "Create club", "cancel_url": "club_list"})


@login_required
def club_edit(request, pk):
    club = _led_club_or_404(request, pk)
    form = ClubForm(request.POST or None, instance=club)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Club updated.")
        return redirect(club)
    return render(
        request,
        "clubs/form.html",
        {"form": form, "title": f"Edit {club.name}", "submit": "Save changes", "cancel_url": club.get_absolute_url()},
    )


@login_required
@require_POST
def club_join(request, pk):
    club = get_object_or_404(Club, pk=pk)
    if club.leader_id == request.user.id:
        messages.error(request, "You lead this club, so you are already part of it.")
    else:
        _, created = Membership.objects.get_or_create(user=request.user, club=club)
        if created:
            messages.success(request, "Join request sent. The club leader will review it.")
        else:
            messages.info(request, "You have already requested to join this club.")
    return redirect(club)


@login_required
@require_POST
def club_leave(request, pk):
    club = get_object_or_404(Club, pk=pk)
    deleted, _ = Membership.objects.filter(user=request.user, club=club).delete()
    if deleted:
        messages.success(request, "You are no longer part of this club.")
    return redirect(club)


@login_required
def club_members(request, pk):
    club = _led_club_or_404(request, pk)
    memberships = club.memberships.select_related("user")
    return render(
        request,
        "clubs/club_members.html",
        {
            "club": club,
            "pending": memberships.filter(status=Membership.PENDING),
            "approved": memberships.filter(status=Membership.APPROVED),
        },
    )


@login_required
@require_POST
def membership_action(request, pk, membership_id, action):
    club = _led_club_or_404(request, pk)
    membership = get_object_or_404(Membership, pk=membership_id, club=club)
    if action == "approve":
        membership.status = Membership.APPROVED
        membership.save(update_fields=["status"])
        messages.success(request, f"{membership.user.display_name} is now a member.")
    elif action in ("reject", "remove"):
        name = membership.user.display_name
        membership.delete()
        messages.success(request, f"{name} was {'declined' if action == 'reject' else 'removed'}.")
    else:
        return HttpResponseForbidden("Unknown action.")
    return redirect("club_members", pk=club.pk)


# --- Events -----------------------------------------------------------------
def event_list(request):
    events = _with_counts(Event.objects.filter(starts_at__gte=timezone.now(), is_cancelled=False))
    return render(request, "clubs/event_list.html", {"events": events})


def event_detail(request, pk):
    event = get_object_or_404(Event.objects.select_related("club__leader").annotate(rsvp_total=Count("rsvps")), pk=pk)
    is_club_leader = request.user.is_authenticated and event.club.leader_id == request.user.id
    has_rsvp = request.user.is_authenticated and event.rsvps.filter(user=request.user).exists()
    can_rsvp = (
        request.user.is_authenticated
        and not is_club_leader
        and not has_rsvp
        and not event.is_cancelled
        and not event.is_past
        and not event.is_full
    )
    attendees = event.rsvps.select_related("user") if is_club_leader else None
    return render(
        request,
        "clubs/event_detail.html",
        {"event": event, "is_club_leader": is_club_leader, "has_rsvp": has_rsvp, "can_rsvp": can_rsvp, "attendees": attendees},
    )


@login_required
def event_create(request, pk):
    club = _led_club_or_404(request, pk)
    form = EventForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        event = form.save(commit=False)
        event.club = club
        event.save()
        messages.success(request, "Event created.")
        return redirect(event)
    return render(
        request,
        "clubs/form.html",
        {"form": form, "title": f"New event for {club.name}", "submit": "Create event", "cancel_url": club.get_absolute_url()},
    )


@login_required
def event_edit(request, pk):
    event = get_object_or_404(Event, pk=pk, club__leader=request.user)
    form = EventForm(request.POST or None, instance=event)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Event updated.")
        return redirect(event)
    return render(
        request,
        "clubs/form.html",
        {"form": form, "title": f"Edit {event.title}", "submit": "Save changes", "cancel_url": event.get_absolute_url()},
    )


@login_required
@require_POST
def event_cancel(request, pk):
    event = get_object_or_404(Event, pk=pk, club__leader=request.user)
    event.is_cancelled = True
    event.save(update_fields=["is_cancelled"])
    messages.success(request, "Event cancelled. Registered attendees can still see it marked as cancelled.")
    return redirect(event)


@login_required
@require_POST
def event_rsvp(request, pk):
    with transaction.atomic():
        event = get_object_or_404(Event.objects.select_for_update().select_related("club"), pk=pk)
        if event.club.leader_id == request.user.id:
            messages.error(request, "You lead this club, so you do not need to register for its events.")
        elif event.is_cancelled or event.is_past:
            messages.error(request, "Registration is closed for this event.")
        elif event.is_full:
            messages.error(request, "This event is full.")
        else:
            _, created = RSVP.objects.get_or_create(user=request.user, event=event)
            if created:
                messages.success(request, "You are registered for this event.")
    return redirect(event)


@login_required
@require_POST
def event_unrsvp(request, pk):
    event = get_object_or_404(Event, pk=pk)
    deleted, _ = RSVP.objects.filter(user=request.user, event=event).delete()
    if deleted:
        messages.success(request, "Your registration was cancelled.")
    return redirect(event)
