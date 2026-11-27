"""Django email backend that sends through Brevo's HTTPS API instead of SMTP.

Free hosts (Render, Railway) block SMTP ports but allow HTTPS, so this works everywhere.
Standard library only. Everything in mailer.py keeps working unchanged, because it builds
normal Django EmailMultiAlternatives messages and this class is just the delivery step.
"""
import base64
import json
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.utils import parseaddr

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

API_URL = "https://api.brevo.com/v3/smtp/email"


class BrevoAPIError(Exception):
    def __init__(self, status, message):
        super().__init__(f"Brevo API error {status}: {message}")
        self.status, self.message = status, message


def _person(address):
    name, email = parseaddr(address)
    return {"email": email, **({"name": name} if name else {})}


def _attachment(item):
    """Accepts Django's (filename, content, mimetype) tuples or MIME parts."""
    if isinstance(item, tuple):
        filename, content = item[0], item[1]
    else:
        filename, content = item.get_filename(), item.get_payload(decode=True)
    if isinstance(content, str):
        content = content.encode("utf-8")
    return {"name": filename, "content": base64.b64encode(content).decode("ascii")}


class BrevoEmailBackend(BaseEmailBackend):
    def __init__(self, fail_silently=False, **kwargs):
        super().__init__(fail_silently=fail_silently, **kwargs)
        self.api_key = settings.BREVO_API_KEY.strip()
        self.timeout = getattr(settings, "EMAIL_TIMEOUT", None) or 10

    def payload(self, message):
        html = next((content for content, mime in getattr(message, "alternatives", []) if mime == "text/html"), None)
        if html is None and message.content_subtype == "html":
            html, text = message.body, None
        else:
            text = message.body
        data = {
            "sender": _person(message.from_email or settings.DEFAULT_FROM_EMAIL),
            "to": [_person(a) for a in message.to],
            "subject": message.subject,
        }
        if html:
            data["htmlContent"] = html
        if text:
            data["textContent"] = text
        if message.cc:
            data["cc"] = [_person(a) for a in message.cc]
        if message.bcc:
            data["bcc"] = [_person(a) for a in message.bcc]
        if message.reply_to:
            data["replyTo"] = _person(message.reply_to[0])
        if message.attachments:
            data["attachment"] = [_attachment(a) for a in message.attachments]
        return data

    def _send(self, message):
        if "\r" in self.api_key or "\n" in self.api_key:
            raise BrevoAPIError(0, "BREVO_API_KEY contains an embedded newline; check its configured value.")
        request = urllib.request.Request(
            API_URL,
            data=json.dumps(self.payload(message)).encode("utf-8"),
            headers={"api-key": self.api_key, "accept": "application/json", "content-type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout):
                return True
        except urllib.error.HTTPError as error:
            try:
                detail = json.loads(error.read().decode() or "{}").get("message", error.reason)
            except ValueError:
                detail = error.reason
            raise BrevoAPIError(error.code, detail) from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise BrevoAPIError(0, f"could not reach Brevo ({error})") from error

    def send_messages(self, email_messages):
        messages = [m for m in email_messages if m.recipients()]
        if not messages:
            return 0
        if len(messages) == 1:
            results = [self._attempt(messages[0])]
        else:  # one request per recipient: send a few at a time so a big announcement stays quick
            with ThreadPoolExecutor(max_workers=min(8, len(messages))) as pool:
                results = list(pool.map(self._attempt, messages))
        errors = [r for r in results if isinstance(r, Exception)]
        if errors and not self.fail_silently:
            raise errors[0]
        return len(results) - len(errors)

    def _attempt(self, message):
        try:
            return self._send(message)
        except Exception as error:
            return error