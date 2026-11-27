import re
from datetime import timedelta
from urllib.parse import parse_qs, urlparse
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import mailer, otp, services, supabase
from .models import RSVP, Club, Event, Membership, OTPChallenge, User
from .tests import make_user

REGISTER = {"username": "amina", "first_name": "Amina", "last_name": "Uwase", "email": "amina@gmail.com",
            "role": "student", "password1": "Str0ng-pass-91", "password2": "Str0ng-pass-91"}
SUPABASE = dict(SUPABASE_URL="https://abc.supabase.co", SUPABASE_ANON_KEY="anon-key-123")


def last_code():
    for message in reversed(mail.outbox):
        found = re.search(r"Your code: (\d{6})", message.body)
        if found:
            return found.group(1)
    raise AssertionError("no code email was sent")


def age_code(user, seconds, purpose="signup"):
    challenge = OTPChallenge.objects.get(user=user, purpose=purpose)
    OTPChallenge.objects.filter(pk=challenge.pk).update(created_at=timezone.now() - timedelta(seconds=seconds))


class OTPFlowTests(TestCase):
    def register(self):
        self.client.post(reverse("register"), REGISTER)
        return User.objects.get(username="amina")

    def test_code_is_emailed_and_valid_code_confirms_and_logs_in(self):
        user = self.register()
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["amina@gmail.com"])
        response = self.client.post(reverse("verify"), {"code": last_code()})
        self.assertRedirects(response, reverse("welcome"))
        user.refresh_from_db()
        self.assertTrue(user.email_verified)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_wrong_codes_count_attempts_then_lock(self):
        user = self.register()
        good = last_code()
        wrong = "000000" if good != "000000" else "111111"
        for _ in range(5):
            response = self.client.post(reverse("verify"), {"code": wrong})
        self.assertContains(response, "Too many wrong attempts")
        self.assertEqual(otp.verify(user, "signup", good).result, otp.LOCKED)  # even the right code is refused
        user.refresh_from_db()
        self.assertFalse(user.email_verified)

    def test_expired_code_is_rejected_and_a_new_one_can_be_requested(self):
        user = self.register()
        old = last_code()
        age_code(user, 301)
        response = self.client.post(reverse("verify"), {"code": old})
        self.assertContains(response, "has expired")
        self.client.post(reverse("verify_resend"))
        self.assertEqual(len(mail.outbox), 2)
        user.refresh_from_db()
        self.assertFalse(user.email_verified)
        self.assertRedirects(self.client.post(reverse("verify"), {"code": last_code()}), reverse("welcome"))

    def test_code_is_still_valid_just_inside_five_minutes(self):
        user = self.register()
        age_code(user, 290)
        self.assertRedirects(self.client.post(reverse("verify"), {"code": last_code()}), reverse("welcome"))

    def test_resend_has_a_cooldown(self):
        self.register()
        self.client.post(reverse("verify_resend"))
        self.assertEqual(len(mail.outbox), 1)  # too soon, nothing new sent

    def test_old_code_stops_working_after_a_new_one_is_issued(self):
        user = self.register()
        old = last_code()
        age_code(user, 120)
        self.client.post(reverse("verify_resend"))
        new = last_code()
        if old != new:
            self.assertEqual(otp.verify(user, "signup", old).result, otp.WRONG)

    def test_logging_in_before_confirming_sends_a_new_code_and_opens_no_session(self):
        user = self.register()
        age_code(user, 120)
        response = self.client.post(reverse("login"), {"username": "amina", "password": "Str0ng-pass-91"})
        self.assertRedirects(response, reverse("verify"))
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(len(mail.outbox), 2)
        self.assertRedirects(self.client.post(reverse("verify"), {"code": last_code()}), reverse("welcome"))

    def test_verify_page_without_a_pending_account_goes_to_login(self):
        self.assertRedirects(self.client.get(reverse("verify")), reverse("login"))

    def test_abandoned_signup_does_not_block_the_real_owner(self):
        self.register()
        again = dict(REGISTER, username="amina2")
        self.client.post(reverse("register"), again)
        self.assertEqual(User.objects.filter(email="amina@gmail.com").count(), 1)
        self.assertTrue(User.objects.filter(username="amina2").exists())

    def test_supabase_mode_delegates_sending_and_checking(self):
        with override_settings(**SUPABASE), mock.patch.object(supabase, "send_email_otp") as send, \
                mock.patch.object(supabase, "verify_email_otp", return_value=True) as check:
            user = self.register()
            send.assert_called_once_with("amina@gmail.com")
            self.assertEqual(len(mail.outbox), 0)  # Supabase sends this one, not Django
            self.assertRedirects(self.client.post(reverse("verify"), {"code": "123456"}), reverse("welcome"))
            check.assert_called_once_with("amina@gmail.com", "123456")
        user.refresh_from_db()
        self.assertTrue(user.email_verified)

    def test_supabase_mode_still_enforces_five_minute_expiry(self):
        with override_settings(**SUPABASE), mock.patch.object(supabase, "send_email_otp"), \
                mock.patch.object(supabase, "verify_email_otp", return_value=True) as check:
            user = self.register()
            age_code(user, 400)
            response = self.client.post(reverse("verify"), {"code": "123456"})
            self.assertContains(response, "has expired")
            check.assert_not_called()


class OnboardingAndProfileTests(TestCase):
    def setUp(self):
        self.user = make_user("jo", verified=True)
        self.user.onboarded = False
        self.user.save()
        self.client.force_login(self.user)
        self.club = Club.objects.create(name="Chess", category="academic", description="Boards", leader=make_user("lead", User.LEADER))

    def test_dashboard_sends_new_users_to_preferences_first(self):
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("welcome"))

    def test_saving_preferences_finishes_onboarding_and_sends_a_welcome_with_suggestions(self):
        response = self.client.post(reverse("welcome"), {"interests": ["academic"], "notify_events": "on"})
        self.assertRedirects(response, reverse("dashboard"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.onboarded)
        self.assertEqual(self.user.interests, ["academic"])
        self.assertFalse(self.user.notify_reminders)
        self.assertIn("Chess", mail.outbox[0].body)

    def test_preferences_can_be_skipped(self):
        self.assertRedirects(self.client.post(reverse("welcome"), {"skip": "1"}), reverse("dashboard"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.onboarded)

    def test_login_sends_unfinished_onboarding_to_preferences(self):
        self.client.logout()
        response = self.client.post(reverse("login"), {"username": "jo", "password": "pass12345!"})
        self.assertRedirects(response, reverse("welcome"))

    def test_profile_details_and_preferences_save(self):
        self.user.onboarded = True
        self.user.save()
        self.client.post(reverse("profile"), {"save_info": "1", "first_name": "Joy", "last_name": "N", "username": "jo", "email": "jo@example.com"})
        self.client.post(reverse("profile"), {"save_prefs": "1", "interests": ["sports", "arts"]})
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Joy")
        self.assertEqual(sorted(self.user.interests), ["arts", "sports"])
        self.assertFalse(self.user.notify_events)

    def test_account_deletion_transfers_owned_club_emails_and_logs_out(self):
        club = Club.objects.create(name="Owned club", description="Club", leader=self.user)
        member = make_user("member")
        membership = Membership.objects.create(user=member, club=club, status=Membership.APPROVED)
        data = {
            "delete_account": "1",
            "confirm_deletion": "on",
            "password_confirmation": "pass12345!",
            f"ownership_{club.pk}": str(membership.pk),
        }

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("profile"), data)

        self.assertRedirects(response, reverse("home"))
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())
        club.refresh_from_db()
        self.assertEqual(club.leader, member)
        member.refresh_from_db()
        self.assertEqual(member.role, User.LEADER)
        self.assertTrue(Membership.objects.filter(pk=membership.pk).exists())
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertIn("permanently deleted", mail.outbox[0].subject.lower())

    def test_account_deletion_requires_a_new_leader_for_clubs_with_approved_members(self):
        club = Club.objects.create(name="Owned club", description="Club", leader=self.user)
        Membership.objects.create(user=make_user("member"), club=club, status=Membership.APPROVED)

        response = self.client.post(reverse("profile"), {
            "delete_account": "1",
            "confirm_deletion": "on",
            "password_confirmation": "pass12345!",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This field is required")
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        self.assertEqual(club.leader, self.user)
        self.assertEqual(mail.outbox, [])

    def test_account_deletion_removes_owned_clubs_without_approved_members(self):
        club = Club.objects.create(name="Empty owned club", description="Club", leader=self.user)
        pending = Membership.objects.create(user=make_user("pending"), club=club)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("profile"), {
                "delete_account": "1",
                "confirm_deletion": "on",
                "password_confirmation": "pass12345!",
            })

        self.assertRedirects(response, reverse("home"))
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())
        self.assertFalse(Club.objects.filter(pk=club.pk).exists())
        self.assertFalse(Membership.objects.filter(pk=pending.pk).exists())
        self.assertEqual(len(mail.outbox), 1)

    def test_account_deletion_requires_explicit_confirmation(self):
        response = self.client.post(reverse("profile"), {
            "delete_account": "1",
            "confirm_deletion": "on",
            "password_confirmation": "wrong-password",
        })

        self.assertEqual(response.status_code, 200)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        self.assertEqual(mail.outbox, [])

    def test_leader_can_change_to_student_and_transfer_club_to_promoted_member(self):
        self.user.role = User.LEADER
        self.user.save(update_fields=["role"])
        club = Club.objects.create(name="Role transfer", description="Club", leader=self.user)
        member = make_user("transfer_member")
        membership = Membership.objects.create(user=member, club=club, status=Membership.APPROVED)

        response = self.client.post(reverse("profile"), {
            "change_role": "1",
            "role": User.STUDENT,
            f"ownership_{club.pk}": str(membership.pk),
            "password_confirmation": "pass12345!",
        })

        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        member.refresh_from_db()
        club.refresh_from_db()
        self.assertEqual(self.user.role, User.STUDENT)
        self.assertEqual((club.leader, member.role), (member, User.LEADER))

    def test_leader_role_change_requires_transfer_for_each_active_club(self):
        self.user.role = User.LEADER
        self.user.save(update_fields=["role"])
        club = Club.objects.create(name="Role transfer required", description="Club", leader=self.user)
        Membership.objects.create(user=make_user("transfer_required"), club=club, status=Membership.APPROVED)

        response = self.client.post(reverse("profile"), {
            "change_role": "1",
            "role": User.STUDENT,
            "password_confirmation": "pass12345!",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This field is required")
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.LEADER)
        self.assertEqual(club.leader, self.user)

    def test_leader_role_change_deletes_club_without_active_members(self):
        self.user.role = User.LEADER
        self.user.save(update_fields=["role"])
        club = Club.objects.create(name="No active takeover", description="Club", leader=self.user)
        inactive = make_user("inactive_member")
        inactive.is_active = False
        inactive.save(update_fields=["is_active"])
        Membership.objects.create(user=inactive, club=club, status=Membership.APPROVED)

        page = self.client.get(reverse("profile"))
        self.assertContains(page, "will be permanently deleted if you change to Student")
        response = self.client.post(reverse("profile"), {
            "change_role": "1",
            "role": User.STUDENT,
            "password_confirmation": "pass12345!",
        })

        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.STUDENT)
        self.assertFalse(Club.objects.filter(pk=club.pk).exists())
        self.assertFalse(Membership.objects.filter(club=club).exists())

    def test_role_change_requires_password(self):
        response = self.client.post(reverse("profile"), {"change_role": "1", "role": User.LEADER})

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.STUDENT)

    def test_email_change_needs_confirmation_of_the_new_address(self):
        self.user.onboarded = True
        self.user.save()
        response = self.client.post(reverse("profile"), {"save_info": "1", "first_name": "Jo", "last_name": "T", "username": "jo", "email": "new@example.com"})
        self.assertRedirects(response, reverse("verify"))
        self.user.refresh_from_db()
        self.assertEqual((self.user.email, self.user.pending_email), ("jo@example.com", "new@example.com"))
        self.assertEqual(mail.outbox[0].to, ["new@example.com"])
        self.client.post(reverse("verify"), {"code": last_code()})
        self.user.refresh_from_db()
        self.assertEqual((self.user.email, self.user.pending_email), ("new@example.com", ""))
        self.assertEqual(mail.outbox[-1].to, ["jo@example.com"])  # security notice to the old address

    def test_cannot_take_an_email_used_by_a_confirmed_account(self):
        self.user.onboarded = True
        self.user.save()
        make_user("other")
        response = self.client.post(reverse("profile"), {"save_info": "1", "first_name": "Jo", "last_name": "T", "username": "jo", "email": "other@example.com"})
        self.assertContains(response, "Another account already uses this email")


class LeaveRequestTests(TestCase):
    def setUp(self):
        self.leader = make_user("lead", User.LEADER)
        self.student = make_user("stu")
        self.club = Club.objects.create(name="Debate", description="Talk", leader=self.leader)
        self.membership = Membership.objects.create(user=self.student, club=self.club, status=Membership.APPROVED)

    def test_member_cannot_leave_directly_only_request(self):
        self.client.force_login(self.student)
        self.client.post(reverse("club_leave", args=[self.club.pk]), {"reason": "Exams"})
        self.membership.refresh_from_db()
        self.assertTrue(self.membership.wants_to_leave)
        self.assertEqual(self.membership.leave_reason, "Exams")
        self.assertEqual(self.club.member_count, 1)  # still a member
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["lead@example.com", "stu@example.com"])
        self.assertContains(self.client.get(self.club.get_absolute_url()), "Leave requested")
        self.assertNotContains(self.client.get(self.club.get_absolute_url()), "Leave club")

    def test_leader_can_let_the_member_go_or_keep_them(self):
        self.membership.leave_requested_at = timezone.now()
        self.membership.save()
        self.client.force_login(self.leader)
        self.client.post(reverse("membership_action", args=[self.club.pk, self.membership.pk, "decline-leave"]), {"password_confirmation": "pass12345!"})
        self.membership.refresh_from_db()
        self.assertFalse(self.membership.wants_to_leave)
        self.membership.leave_requested_at = timezone.now()
        self.membership.save()
        self.client.post(reverse("membership_action", args=[self.club.pk, self.membership.pk, "approve-leave"]), {"password_confirmation": "pass12345!"})
        self.assertFalse(Membership.objects.filter(pk=self.membership.pk).exists())
        self.assertIn("approved", mail.outbox[-1].body)

    def test_leader_can_review_leave_requests_from_member_list(self):
        self.membership.leave_requested_at = timezone.now()
        self.membership.leave_reason = "Exams"
        self.membership.save()
        self.client.force_login(self.leader)

        response = self.client.get(reverse("club_members", args=[self.club.pk]))

        self.assertContains(response, "Leave requests")
        self.assertContains(response, "Exams")
        self.assertContains(response, "Let them leave")
        self.assertContains(response, "Keep member")
        self.assertContains(response, reverse("membership_action", args=[self.club.pk, self.membership.pk, "approve-leave"]))
        self.assertContains(response, reverse("membership_action", args=[self.club.pk, self.membership.pk, "decline-leave"]))
        self.assertNotContains(response, reverse("membership_action", args=[self.club.pk, self.membership.pk, "remove"]))

    def test_club_detail_counts_leave_requests_for_leader_review_badge(self):
        self.membership.leave_requested_at = timezone.now()
        self.membership.save()
        Membership.objects.create(user=make_user("pending"), club=self.club)
        self.client.force_login(self.leader)

        response = self.client.get(self.club.get_absolute_url())

        self.assertContains(response, "2 new")

    def test_only_the_club_leader_decides(self):
        self.client.force_login(make_user("other", User.LEADER))
        response = self.client.post(reverse("membership_action", args=[self.club.pk, self.membership.pk, "approve-leave"]))
        self.assertEqual(response.status_code, 404)

    def test_member_can_withdraw_a_leave_request(self):
        self.membership.leave_requested_at = timezone.now()
        self.membership.save()
        self.client.force_login(self.student)
        self.client.post(reverse("club_leave_cancel", args=[self.club.pk]))
        self.membership.refresh_from_db()
        self.assertTrue(self.membership.wants_to_leave)
        self.client.post(reverse("club_leave_cancel", args=[self.club.pk]), {"password_confirmation": "pass12345!"})
        self.membership.refresh_from_db()
        self.assertFalse(self.membership.wants_to_leave)

    def test_pending_join_request_can_be_withdrawn_directly(self):
        pending = Membership.objects.create(user=make_user("p"), club=self.club)
        self.client.force_login(pending.user)
        self.client.post(reverse("club_leave", args=[self.club.pk]))
        self.assertTrue(Membership.objects.filter(pk=pending.pk).exists())
        self.client.post(reverse("club_leave", args=[self.club.pk]), {"password_confirmation": "pass12345!"})
        self.assertFalse(Membership.objects.filter(pk=pending.pk).exists())

    def test_leader_dashboard_counts_leave_requests_as_work_to_review(self):
        self.membership.leave_requested_at = timezone.now()
        self.membership.save()
        self.client.force_login(self.leader)
        stats = {s["label"]: s for s in self.client.get(reverse("dashboard")).context["stats"]}
        self.assertEqual(stats["Requests to review"]["value"], 1)


class EmailNotificationTests(TestCase):
    def setUp(self):
        self.leader = make_user("lead", User.LEADER)
        self.club = Club.objects.create(name="Runners", category="sports", description="Run", leader=self.leader)
        self.future = timezone.now() + timedelta(days=2)

    def event(self, **kw):
        defaults = dict(club=self.club, title="Park run", description="5k", venue="Track", starts_at=self.future)
        defaults.update(kw)
        return Event.objects.create(**defaults)

    def test_join_request_emails_leader_and_student_then_approval_emails_student(self):
        student = make_user("stu")
        self.client.force_login(student)
        self.client.post(reverse("club_join", args=[self.club.pk]))
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["lead@example.com", "stu@example.com"])
        mail.outbox.clear()
        membership = Membership.objects.get(user=student)
        self.client.force_login(self.leader)
        self.client.post(reverse("membership_action", args=[self.club.pk, membership.pk, "approve"]))
        self.assertEqual(mail.outbox[0].to, ["stu@example.com"])
        self.assertIn("Welcome to Runners", mail.outbox[0].subject)

    def test_declined_and_removed_members_are_told(self):
        a, b = make_user("a"), make_user("b")
        ma, mb = Membership.objects.create(user=a, club=self.club), Membership.objects.create(user=b, club=self.club, status="approved")
        self.client.force_login(self.leader)
        self.client.post(reverse("membership_action", args=[self.club.pk, ma.pk, "reject"]))
        self.assertTrue(Membership.objects.filter(pk=ma.pk).exists())
        self.assertEqual(mail.outbox, [])
        self.client.post(reverse("membership_action", args=[self.club.pk, ma.pk, "reject"]), {"password_confirmation": "pass12345!"})
        self.client.post(reverse("membership_action", args=[self.club.pk, mb.pk, "remove"]), {"password_confirmation": "pass12345!"})
        self.assertEqual([m.to[0] for m in mail.outbox], ["a@example.com", "b@example.com"])

    def test_registration_email_carries_a_calendar_file(self):
        event = self.event()
        self.client.force_login(make_user("stu"))
        self.client.post(reverse("event_rsvp", args=[event.pk]))
        message = mail.outbox[0]
        self.assertIn("You are registered", message.subject)
        name, content, mime = message.attachments[0]
        self.assertEqual(mime, "text/calendar")
        self.assertIn("BEGIN:VEVENT", content)
        self.assertIn("SUMMARY:Park run", content)

    def test_new_event_goes_to_members_and_interested_people_who_opted_in(self):
        member = make_user("member")
        Membership.objects.create(user=member, club=self.club, status="approved")
        quiet = make_user("quiet"); quiet.notify_events = False; quiet.save()
        Membership.objects.create(user=quiet, club=self.club, status="approved")
        fan = make_user("fan"); fan.interests = ["sports"]; fan.save()
        other = make_user("other"); other.interests = ["arts"]; other.save()
        make_user("nobody")
        self.client.force_login(self.leader)
        self.client.post(reverse("event_create", args=[self.club.pk]), {
            "title": "Relay", "venue": "Track", "starts_at": (timezone.localtime() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"),
            "capacity": "", "description": "Relay day"})
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["fan@example.com", "member@example.com"])
        self.assertIn("Manage your email preferences", mail.outbox[0].body)

    def test_cancelling_or_moving_an_event_tells_registrants(self):
        event = self.event()
        RSVP.objects.create(user=make_user("stu"), event=event)
        self.client.force_login(self.leader)
        new_time = (timezone.localtime() + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M")
        self.client.post(reverse("event_edit", args=[event.pk]), {"title": "Park run", "venue": "Track", "starts_at": new_time, "capacity": "", "description": "5k"})
        self.assertIn("Update", mail.outbox[-1].subject)
        self.client.post(reverse("event_cancel", args=[event.pk]), {"password_confirmation": "pass12345!"})
        self.assertIn("Cancelled", mail.outbox[-1].subject)
        self.assertEqual(mail.outbox[-1].to, ["stu@example.com"])

    def test_editing_only_the_description_sends_nothing(self):
        event = self.event()
        RSVP.objects.create(user=make_user("stu"), event=event)
        self.client.force_login(self.leader)
        self.client.post(reverse("event_edit", args=[event.pk]), {
            "title": "Park run", "venue": "Track", "starts_at": timezone.localtime(self.future).strftime("%Y-%m-%dT%H:%M"),
            "capacity": "", "description": "Now with snacks"})
        self.assertEqual(len(mail.outbox), 0)

    def test_reminder_command_emails_registrants_once(self):
        soon = self.event(starts_at=timezone.now() + timedelta(hours=5))
        RSVP.objects.create(user=make_user("yes"), event=soon)
        off = make_user("off"); off.notify_reminders = False; off.save()
        RSVP.objects.create(user=off, event=soon)
        self.event(title="Far away", starts_at=timezone.now() + timedelta(days=4))
        call_command("send_event_reminders")
        call_command("send_event_reminders")
        self.assertEqual([m.to[0] for m in mail.outbox], ["yes@example.com"])

    def test_suggestion_command_sends_matches_once_a_week(self):
        fan = make_user("fan"); fan.interests = ["sports"]; fan.save()
        make_user("plain")
        call_command("send_club_suggestions")
        call_command("send_club_suggestions")
        self.assertEqual([m.to[0] for m in mail.outbox], ["fan@example.com"])
        self.assertIn("Runners", mail.outbox[0].body)

    def test_suggestions_skip_clubs_already_joined_or_led(self):
        fan = make_user("fan"); fan.interests = ["sports"]; fan.save()
        Membership.objects.create(user=fan, club=self.club)
        self.assertEqual(services.suggested_clubs(fan), [])
        self.assertEqual(services.suggested_clubs(self.leader), [])

    def test_password_reset_email_is_sent_for_a_known_address(self):
        make_user("stu")
        self.client.post(reverse("password_reset"), {"email": "stu@example.com"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/password/reset/", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].alternatives[0][1], "text/html")

    def test_mail_failure_never_breaks_the_action(self):
        student = make_user("stu")
        self.client.force_login(student)
        with mock.patch("django.core.mail.get_connection", side_effect=RuntimeError("smtp down")):
            response = self.client.post(reverse("club_join", args=[self.club.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Membership.objects.filter(user=student, club=self.club).exists())


class GoogleLoginTests(TestCase):
    def setUp(self):
        self.user = make_user("gina")
        self.user.email = "gina@gmail.com"
        self.user.save()

    def start(self):
        with override_settings(**SUPABASE):
            return self.client.get(reverse("google_start"))

    def callback(self, info, **extra):
        with override_settings(**SUPABASE), mock.patch.object(supabase, "exchange_code", return_value=info) as ex:
            response = self.client.get(reverse("google_callback"), {"code": "abc"})
            return response, ex

    def test_login_page_shows_google_only_when_supabase_is_configured(self):
        self.assertNotContains(self.client.get(reverse("login")), "Continue with Google")
        with override_settings(**SUPABASE):
            self.assertContains(self.client.get(reverse("login")), "Continue with Google")

    def test_start_redirects_to_supabase_with_pkce(self):
        response = self.start()
        self.assertEqual(response.status_code, 302)
        self.assertIn("https://abc.supabase.co/auth/v1/authorize?", response["Location"])
        self.assertIn("provider=google", response["Location"])
        self.assertIn("code_challenge_method=s256", response["Location"])
        self.assertIn("google_verifier", self.client.session)

    def test_start_uses_configured_public_site_url_for_callback(self):
        site_url = "https://clubhub.example.com"
        with override_settings(**SUPABASE, SITE_URL=site_url):
            response = self.client.get(reverse("google_start"))

        redirect_to = parse_qs(urlparse(response["Location"]).query)["redirect_to"][0]
        self.assertEqual(redirect_to, f"{site_url}/auth/google/callback/")

    def test_callback_path_is_rooted_even_if_site_url_contains_a_path(self):
        site_url = "https://clubhub.example.com/login"
        with override_settings(**SUPABASE, SITE_URL=site_url):
            response = self.client.get(reverse("google_start"))

        redirect_to = parse_qs(urlparse(response["Location"]).query)["redirect_to"][0]
        self.assertEqual(redirect_to, "https://clubhub.example.com/auth/google/callback/")

    def test_start_is_refused_when_not_configured(self):
        self.assertRedirects(self.client.get(reverse("google_start")), reverse("login"))

    def test_gmail_account_with_confirmed_email_can_sign_in(self):
        self.start()
        response, exchange = self.callback({"email": "Gina@Gmail.com", "email_confirmed_at": "2026-01-01"})
        self.assertRedirects(response, reverse("dashboard"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)
        self.assertEqual(exchange.call_args[0][0], "abc")

    def test_google_never_creates_accounts(self):
        self.start()
        response, _ = self.callback({"email": "stranger@gmail.com", "email_confirmed_at": "x"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("login"))
        self.assertFalse(User.objects.filter(email="stranger@gmail.com").exists())
        self.assertNotIn("_auth_user_id", self.client.session)
        login_page = self.client.get(response.url)
        self.assertContains(login_page, "There is no ClubHub account registered with stranger@gmail.com")
        self.assertContains(login_page, "Google sign-in does not create ClubHub accounts")

    def test_google_login_explains_when_matching_clubhub_account_is_unconfirmed(self):
        self.user.email_verified = False
        self.user.save(update_fields=["email_verified"])
        self.start()

        response, _ = self.callback({"email": "gina@gmail.com", "email_confirmed_at": "x"})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("login"))
        self.assertContains(self.client.get(response.url), "has not confirmed its email yet")

    def test_non_gmail_and_unconfirmed_accounts_are_refused(self):
        other = make_user("corp")
        self.start()
        self.callback({"email": other.email, "email_confirmed_at": "x"})
        self.assertNotIn("_auth_user_id", self.client.session)
        unverified = make_user("new", verified=False); unverified.email = "new@gmail.com"; unverified.save()
        self.start()
        self.callback({"email": "new@gmail.com", "email_confirmed_at": "x"})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_callback_without_a_started_flow_is_refused(self):
        with override_settings(**SUPABASE):
            response = self.client.get(reverse("google_callback"), {"code": "abc"})
        self.assertRedirects(response, reverse("login"))

    def test_unfinished_onboarding_goes_to_preferences_after_google(self):
        self.user.onboarded = False
        self.user.save()
        self.start()
        response, _ = self.callback({"email": "gina@gmail.com", "email_confirmed_at": "x"})
        self.assertRedirects(response, reverse("welcome"))


class SupabaseClientTests(TestCase):
    def test_pkce_challenge_matches_verifier(self):
        import base64, hashlib
        verifier, challenge = supabase.new_pkce_pair()
        expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(challenge, expected)

    def test_placeholders_do_not_count_as_configured(self):
        with override_settings(SUPABASE_URL="https://your-project-ref.supabase.co", SUPABASE_ANON_KEY="your-anon-or-publishable-key"):
            self.assertFalse(supabase.configured())

    def test_rejected_code_is_false_but_outages_raise(self):
        with override_settings(**SUPABASE):
            with mock.patch.object(supabase, "_request", side_effect=supabase.SupabaseError(403, "otp_expired", "x")):
                self.assertFalse(supabase.verify_email_otp("a@b.c", "123456"))
            with mock.patch.object(supabase, "_request", side_effect=supabase.SupabaseError(0, "unreachable", "x")):
                with self.assertRaises(supabase.SupabaseError):
                    supabase.verify_email_otp("a@b.c", "123456")

    def test_ics_escapes_special_characters(self):
        club = Club.objects.create(name="C", description="d", leader=make_user("l", User.LEADER))
        event = Event.objects.create(club=club, title="A, B; C", description="line1\nline2", venue="Hall", starts_at=timezone.now())
        ics = services.build_ics(event)
        self.assertIn("SUMMARY:A\\, B\\; C", ics)
        self.assertIn("line1\\nline2", ics)
