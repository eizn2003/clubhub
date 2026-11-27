"""One-time email codes: 5-minute expiry, limited attempts, resend cooldown.

Delivery and checking go through Supabase Auth when it is configured, otherwise a local
6-digit code is emailed by Django. Everything else (expiry, attempts, cooldown) is enforced here
in both modes, so behaviour is identical.
"""
import hashlib
import hmac
import secrets
from dataclasses import dataclass

from django.conf import settings
from django.utils.crypto import constant_time_compare

from . import mailer, supabase
from .models import OTPChallenge

OK, WRONG, EXPIRED, LOCKED, MISSING = "ok", "wrong", "expired", "locked", "missing"


class OTPDeliveryError(Exception):
    """The code could not be sent or checked right now."""


@dataclass
class Outcome:
    result: str
    attempts_left: int = 0


def _digest(challenge_id, code):
    return hmac.new(settings.SECRET_KEY.encode(), f"{challenge_id}:{code}".encode(), hashlib.sha256).hexdigest()


def current(user, purpose):
    return OTPChallenge.objects.filter(user=user, purpose=purpose).first()


def is_expired(challenge):
    return challenge is None or challenge.age_seconds > settings.OTP_TTL_SECONDS


def seconds_left(challenge):
    return 0 if is_expired(challenge) else int(settings.OTP_TTL_SECONDS - challenge.age_seconds)


def resend_wait(challenge):
    if challenge is None:
        return 0
    return max(0, int(settings.OTP_RESEND_SECONDS - challenge.age_seconds) + (1 if challenge.age_seconds % 1 else 0))


def issue(user, purpose, email):
    """Replace any earlier code with a fresh one and send it. Raises OTPDeliveryError on failure."""
    OTPChallenge.objects.filter(user=user, purpose=purpose).delete()
    challenge = OTPChallenge.objects.create(user=user, purpose=purpose, email=email)
    try:
        if supabase.configured():
            supabase.send_email_otp(email)
        else:
            code = f"{secrets.randbelow(10**6):06d}"
            challenge.code_hash = _digest(challenge.pk, code)
            challenge.save(update_fields=["code_hash"])
            mailer.send_otp(email, code, purpose)
    except Exception as error:  # delivery failed: do not leave a code the user never received
        challenge.delete()
        raise OTPDeliveryError(str(error)) from error
    return challenge


def verify(user, purpose, code):
    challenge = current(user, purpose)
    if challenge is None:
        return Outcome(MISSING)
    if is_expired(challenge):
        return Outcome(EXPIRED)
    if challenge.attempts >= settings.OTP_MAX_ATTEMPTS:
        return Outcome(LOCKED)
    try:
        if supabase.configured():
            valid = supabase.verify_email_otp(challenge.email, code)
        else:
            valid = bool(challenge.code_hash) and constant_time_compare(challenge.code_hash, _digest(challenge.pk, code))
    except supabase.SupabaseError as error:
        raise OTPDeliveryError(error.message) from error
    if valid:
        challenge.delete()
        return Outcome(OK)
    challenge.attempts += 1
    challenge.save(update_fields=["attempts"])
    left = settings.OTP_MAX_ATTEMPTS - challenge.attempts
    return Outcome(LOCKED if left <= 0 else WRONG, max(left, 0))
