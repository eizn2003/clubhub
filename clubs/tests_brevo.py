import base64
import io
import json
import urllib.error
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import mailer
from .brevo_backend import BrevoAPIError
from .models import Club, Event, User
from .tests import make_user

BREVO = dict(
    EMAIL_BACKEND="clubs.brevo_backend.BrevoEmailBackend",
    BREVO_API_KEY="xkeysib-test",
    DEFAULT_FROM_EMAIL="ClubHub <hello@example.com>",
)


def fake_response():
    response = mock.MagicMock()
    response.__enter__.return_value = response
    return response


def sent_payloads(urlopen):
    return [json.loads(call.args[0].data.decode()) for call in urlopen.call_args_list]


@override_settings(**BREVO)
class BrevoBackendTests(TestCase):
    def test_message_is_posted_to_brevo_with_key_sender_and_both_bodies(self):
        with mock.patch("urllib.request.urlopen", return_value=fake_response()) as urlopen:
            message = mailer.build("amina@example.com", "Hello", heading="Big news", paragraphs=["Details here"],
                                   button=("Open", "http://x/y"))
            self.assertEqual(message.send(), 1)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(request.get_header("Api-key"), "xkeysib-test")
        data = sent_payloads(urlopen)[0]
        self.assertEqual(data["sender"], {"name": "ClubHub", "email": "hello@example.com"})
        self.assertEqual(data["to"], [{"email": "amina@example.com"}])
        self.assertEqual(data["subject"], "Hello")
        self.assertIn("Big news", data["htmlContent"])
        self.assertIn("Details here", data["textContent"])

    def test_calendar_attachment_is_base64_with_a_filename(self):
        event_user = make_user("lead", User.LEADER)
        club = Club.objects.create(name="Runners", description="d", leader=event_user)
        event = Event.objects.create(club=club, title="Park run", description="5k", venue="Track", starts_at=timezone.now() + timedelta(days=2))
        with mock.patch("urllib.request.urlopen", return_value=fake_response()) as urlopen:
            mailer.rsvp_confirmation(make_user("stu"), event)
        attachment = sent_payloads(urlopen)[0]["attachment"][0]
        self.assertEqual(attachment["name"], "clubhub-event.ics")
        self.assertIn("SUMMARY:Park run", base64.b64decode(attachment["content"]).decode())

    def test_several_messages_go_out_as_separate_requests(self):
        with mock.patch("urllib.request.urlopen", return_value=fake_response()) as urlopen:
            messages = [mailer.build(f"u{i}@example.com", "Hi", heading="Hi") for i in range(5)]
            self.assertEqual(mailer.deliver(messages), 5)
        self.assertEqual(sorted(p["to"][0]["email"] for p in sent_payloads(urlopen)), [f"u{i}@example.com" for i in range(5)])

    def test_api_errors_raise_for_callers_that_need_to_know(self):
        error = urllib.error.HTTPError("u", 401, "Unauthorized", None, io.BytesIO(b'{"code":"unauthorized","message":"Key not found"}'))
        with mock.patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(BrevoAPIError) as caught:
                mailer.build("a@example.com", "Hi", heading="Hi").send()
        self.assertEqual(caught.exception.status, 401)
        self.assertIn("Key not found", str(caught.exception))

    def test_api_key_outer_whitespace_is_trimmed(self):
        with override_settings(BREVO_API_KEY=" xkeysib-test\n"), \
                mock.patch("urllib.request.urlopen", return_value=fake_response()) as urlopen:
            self.assertEqual(mailer.build("a@example.com", "Hi", heading="Hi").send(), 1)
        self.assertEqual(urlopen.call_args.args[0].get_header("Api-key"), "xkeysib-test")

    def test_embedded_api_key_newline_is_rejected_without_exposing_key(self):
        secret = "xkeysib-private\nvalue"
        with override_settings(BREVO_API_KEY=secret), mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(BrevoAPIError) as caught:
                mailer.build("a@example.com", "Hi", heading="Hi").send()
        self.assertIn("embedded newline", str(caught.exception))
        self.assertNotIn(secret, str(caught.exception))
        urlopen.assert_not_called()

    def test_failures_never_break_a_user_action(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
            with self.assertLogs("clubs.mailer", "ERROR"):
                self.assertEqual(mailer.deliver([mailer.build("a@example.com", "Hi", heading="Hi")]), 0)

    def test_one_failed_recipient_does_not_stop_the_others(self):
        calls = {"n": 0}
        def flaky(request, timeout=None):
            calls["n"] += 1
            if json.loads(request.data.decode())["to"][0]["email"] == "bad@example.com":
                raise urllib.error.URLError("boom")
            return fake_response()
        backend = __import__("clubs.brevo_backend", fromlist=["x"]).BrevoEmailBackend(fail_silently=True)
        with mock.patch("urllib.request.urlopen", side_effect=flaky):
            sent = backend.send_messages([mailer.build(a, "Hi", heading="Hi") for a in ("ok@example.com", "bad@example.com", "fine@example.com")])
        self.assertEqual((sent, calls["n"]), (2, 3))

    def test_a_real_action_sends_through_brevo(self):
        lead = make_user("lead", User.LEADER)
        club = Club.objects.create(name="Runners", description="d", leader=lead)
        event = Event.objects.create(club=club, title="Park run", description="5k", venue="Track", starts_at=timezone.now() + timedelta(days=2))
        self.client.force_login(make_user("stu"))
        with mock.patch("urllib.request.urlopen", return_value=fake_response()) as urlopen:
            self.client.post(reverse("event_rsvp", args=[event.pk]))
        self.assertEqual(len(mail.outbox), 0)  # nothing went to the in-memory test outbox: Brevo handled it
        self.assertIn("You are registered", sent_payloads(urlopen)[0]["subject"])