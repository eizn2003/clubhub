from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import RSVP, Club, Event, Membership, User


def make_user(username, role=User.STUDENT):
    return User.objects.create_user(username, f"{username}@example.com", "pass12345!", role=role, first_name=username.title(), last_name="Test")


class AuthTests(TestCase):
    def test_register_logs_in_and_sets_role(self):
        response = self.client.post(reverse("register"), {
            "username": "amina", "first_name": "Amina", "last_name": "K", "email": "amina@example.com",
            "role": "leader", "password1": "Str0ng-pass-91", "password2": "Str0ng-pass-91",
        })
        self.assertRedirects(response, reverse("dashboard"))
        self.assertTrue(User.objects.get(username="amina").is_leader)

    def test_register_rejects_duplicate_email(self):
        make_user("first")
        response = self.client.post(reverse("register"), {
            "username": "second", "first_name": "S", "last_name": "T", "email": "FIRST@example.com",
            "role": "student", "password1": "Str0ng-pass-91", "password2": "Str0ng-pass-91",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="second").exists())

    def test_dashboard_requires_login(self):
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)


class ClubAndMembershipTests(TestCase):
    def setUp(self):
        self.leader = make_user("leader", User.LEADER)
        self.student = make_user("student")
        self.club = Club.objects.create(name="Debate", description="Weekly debates", leader=self.leader)

    def test_student_cannot_create_club(self):
        self.client.force_login(self.student)
        self.client.post(reverse("club_create"), {"name": "Chess", "category": "other", "description": "x"})
        self.assertFalse(Club.objects.filter(name="Chess").exists())

    def test_leader_creates_club(self):
        self.client.force_login(self.leader)
        response = self.client.post(reverse("club_create"), {"name": "Chess", "category": "other", "description": "Board games"})
        club = Club.objects.get(name="Chess")
        self.assertRedirects(response, club.get_absolute_url())
        self.assertEqual(club.leader, self.leader)

    def test_join_request_then_approval(self):
        self.client.force_login(self.student)
        self.client.post(reverse("club_join", args=[self.club.pk]))
        membership = Membership.objects.get(user=self.student, club=self.club)
        self.assertEqual(membership.status, Membership.PENDING)
        self.assertEqual(self.club.member_count, 0)

        self.client.force_login(self.leader)
        self.client.post(reverse("membership_action", args=[self.club.pk, membership.pk, "approve"]))
        membership.refresh_from_db()
        self.assertEqual(membership.status, Membership.APPROVED)
        self.assertEqual(self.club.member_count, 1)

    def test_only_owner_can_manage_members(self):
        other_leader = make_user("other", User.LEADER)
        membership = Membership.objects.create(user=self.student, club=self.club)
        self.client.force_login(other_leader)
        response = self.client.post(reverse("membership_action", args=[self.club.pk, membership.pk, "approve"]))
        self.assertEqual(response.status_code, 404)
        membership.refresh_from_db()
        self.assertEqual(membership.status, Membership.PENDING)

    def test_join_is_post_only(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("club_join", args=[self.club.pk])).status_code, 405)


class EventTests(TestCase):
    def setUp(self):
        self.leader = make_user("leader", User.LEADER)
        self.student = make_user("student")
        self.club = Club.objects.create(name="Debate", description="Weekly debates", leader=self.leader)

    def make_event(self, **kwargs):
        defaults = dict(club=self.club, title="Open night", description="Talks", venue="Hall A", starts_at=timezone.now() + timedelta(days=3))
        defaults.update(kwargs)
        return Event.objects.create(**defaults)

    def event_payload(self, **kwargs):
        data = {"title": "Final", "starts_at": (timezone.localtime() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"), "venue": "Hall B", "capacity": "", "description": "Finals"}
        data.update(kwargs)
        return data

    def test_leader_creates_event(self):
        self.client.force_login(self.leader)
        response = self.client.post(reverse("event_create", args=[self.club.pk]), self.event_payload())
        event = Event.objects.get(title="Final")
        self.assertRedirects(response, event.get_absolute_url())

    def test_event_in_the_past_is_rejected(self):
        self.client.force_login(self.leader)
        past = (timezone.localtime() - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        response = self.client.post(reverse("event_create", args=[self.club.pk]), self.event_payload(starts_at=past))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Event.objects.filter(title="Final").exists())

    def test_non_owner_cannot_create_event(self):
        self.client.force_login(self.student)
        response = self.client.post(reverse("event_create", args=[self.club.pk]), self.event_payload())
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Event.objects.count(), 0)

    def test_rsvp_and_cancel_registration(self):
        event = self.make_event()
        self.client.force_login(self.student)
        self.client.post(reverse("event_rsvp", args=[event.pk]))
        self.client.post(reverse("event_rsvp", args=[event.pk]))  # duplicate is ignored
        self.assertEqual(RSVP.objects.filter(event=event).count(), 1)
        self.client.post(reverse("event_unrsvp", args=[event.pk]))
        self.assertEqual(RSVP.objects.filter(event=event).count(), 0)

    def test_capacity_is_enforced(self):
        event = self.make_event(capacity=1)
        RSVP.objects.create(user=make_user("first"), event=event)
        self.client.force_login(self.student)
        self.client.post(reverse("event_rsvp", args=[event.pk]))
        self.assertFalse(RSVP.objects.filter(user=self.student, event=event).exists())

    def test_cancelled_event_blocks_rsvp_and_is_hidden_from_list(self):
        event = self.make_event()
        self.client.force_login(self.leader)
        self.client.post(reverse("event_cancel", args=[event.pk]))
        event.refresh_from_db()
        self.assertTrue(event.is_cancelled)
        self.client.force_login(self.student)
        self.client.post(reverse("event_rsvp", args=[event.pk]))
        self.assertEqual(RSVP.objects.count(), 0)
        self.assertNotContains(self.client.get(reverse("event_list")), "Open night")

    def test_attendee_list_visible_only_to_leader(self):
        event = self.make_event()
        RSVP.objects.create(user=self.student, event=event)
        self.client.force_login(self.leader)
        self.assertContains(self.client.get(event.get_absolute_url()), "student@example.com")
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get(event.get_absolute_url()), "student@example.com")


class PageSmokeTests(TestCase):
    def test_public_pages_render(self):
        for name in ("club_list", "event_list", "login", "register"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_leader_and_student_dashboards_render(self):
        for role in (User.LEADER, User.STUDENT):
            self.client.force_login(make_user(f"u_{role}", role))
            self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_no_border_radius_in_stylesheet(self):
        import pathlib
        css = (pathlib.Path(__file__).resolve().parent.parent / "static/css/app.css").read_text()
        import re
        values = re.findall(r"border-radius\s*:\s*([^;}]+)", css)
        self.assertTrue(values)
        self.assertTrue(all(v.strip().startswith("0") for v in values))
