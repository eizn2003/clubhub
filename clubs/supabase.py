"""The only module that talks to Supabase Auth. Standard library only, no SDK.

Supabase Auth provides: emailed one-time codes (/otp and /verify) and Google OAuth with PKCE
(/authorize and /token). Supabase does not offer a general "send any email" API, so notification
emails go through Django's mail framework instead (see mailer.py).
"""
import base64
import hashlib
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings


class SupabaseError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def configured():
    url, key = settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY
    return bool(url and key) and "your-" not in url and not key.startswith("your-")


def google_enabled():
    return configured() and settings.GOOGLE_LOGIN_ENABLED


def _request(path, payload=None, method="POST", timeout=10):
    headers = {"apikey": settings.SUPABASE_ANON_KEY, "Content-Type": "application/json"}
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(settings.SUPABASE_URL.rstrip("/") + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode() or "{}")
    except urllib.error.HTTPError as error:
        try:
            info = json.loads(error.read().decode() or "{}")
        except ValueError:
            info = {}
        code = info.get("error_code") or info.get("error") or "error"
        message = info.get("msg") or info.get("error_description") or info.get("message") or str(error)
        raise SupabaseError(error.code, code, message) from None
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise SupabaseError(0, "unreachable", "Supabase could not be reached.") from error


# --- Email one-time codes ---------------------------------------------------------
def send_email_otp(email):
    """Ask Supabase to email a one-time code. Expiry is set in the Supabase dashboard (300 seconds)."""
    _request("/auth/v1/otp", {"email": email, "create_user": True})


def verify_email_otp(email, token):
    """True if Supabase accepts the code, False if it is wrong or expired. Other failures raise."""
    try:
        _request("/auth/v1/verify", {"type": "email", "email": email, "token": token})
        return True
    except SupabaseError as error:
        if error.status in (400, 401, 403, 404, 422):
            return False
        raise


# --- Google sign-in (PKCE) --------------------------------------------------------
def new_pkce_pair():
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def google_authorize_url(redirect_to, challenge):
    query = urllib.parse.urlencode(
        {"provider": "google", "redirect_to": redirect_to, "code_challenge": challenge, "code_challenge_method": "s256"}
    )
    return f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/authorize?{query}"


def exchange_code(code, verifier):
    """Swap the callback code for the signed-in Supabase user (dict with email, user_metadata, ...)."""
    session = _request("/auth/v1/token?grant_type=pkce", {"auth_code": code, "code_verifier": verifier})
    return session.get("user") or {}
