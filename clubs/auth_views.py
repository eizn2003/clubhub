"""Registration with email confirmation, onboarding, profile and Google sign-in."""
from urllib.parse import urljoin

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render, resolve_url
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import account_actions, mailer, otp, services, supabase
from .forms import AccountDeletionForm, OTPForm, PreferencesForm, ProfileForm, RegisterForm, RoleChangeForm
from .models import Club, Membership, OTPChallenge, User
from .security import password_confirmation_valid

PENDING = "pending_user_id"
GMAIL_ONLY_HINT = "Google sign-in works for Gmail addresses."


def _send_code(request, user, purpose, email, respect_cooldown=True):
    """Send a fresh code unless one went out a moment ago. Returns 'sent', 'recent' or 'failed'."""
    if respect_cooldown and otp.resend_wait(otp.current(user, purpose)) > 0:
        return "recent"
    try:
        otp.issue(user, purpose, email)
        return "sent"
    except otp.OTPDeliveryError:
        return "failed"


def _verification_subject(request):
    """Who is confirming what: (user, purpose, email) or None."""
    if request.user.is_authenticated and request.user.pending_email:
        return request.user, OTPChallenge.EMAIL_CHANGE, request.user.pending_email
    user_id = request.session.get(PENDING)
    user = User.objects.filter(pk=user_id, email_verified=False).first() if user_id else None
    if user:
        return user, OTPChallenge.SIGNUP, user.email
    request.session.pop(PENDING, None)
    return None


# --- Registration and confirmation --------------------------------------------------
def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        request.session[PENDING] = user.pk
        status = _send_code(request, user, OTPChallenge.SIGNUP, user.email, respect_cooldown=False)
        if status == "failed":
            messages.error(request, "Your account is created, but we could not send the code. Use the resend button to try again.")
        return redirect("verify")
    return render(request, "registration/register.html", {"form": form})


def verify(request):
    subject = _verification_subject(request)
    if subject is None:
        return redirect("dashboard" if request.user.is_authenticated else "login")
    user, purpose, email = subject
    form = OTPForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            outcome = otp.verify(user, purpose, form.cleaned_data["code"])
        except otp.OTPDeliveryError:
            form.add_error("code", "We could not check the code right now. Please try again in a moment.")
        else:
            if outcome.result == otp.OK:
                return _complete_verification(request, user, purpose)
            text = {
                otp.WRONG: f"That code is not right. {outcome.attempts_left} attempt{'s' if outcome.attempts_left != 1 else ''} left.",
                otp.EXPIRED: "That code has expired. Send yourself a new one below.",
                otp.LOCKED: "Too many wrong attempts for this code. Send yourself a new one below.",
                otp.MISSING: "There is no active code. Send yourself a new one below.",
            }[outcome.result]
            form.add_error("code", text)
    challenge = otp.current(user, purpose)
    return render(request, "registration/verify.html", {
        "form": form, "email_masked": services.mask_email(email), "purpose": purpose,
        "seconds_left": otp.seconds_left(challenge), "resend_wait": otp.resend_wait(challenge),
        "locked": bool(challenge and challenge.attempts >= settings.OTP_MAX_ATTEMPTS),
    })


def _complete_verification(request, user, purpose):
    if purpose == OTPChallenge.SIGNUP:
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        request.session.pop(PENDING, None)
        login(request, user)
        messages.success(request, "Email confirmed. Welcome to ClubHub.")
        return redirect("welcome" if not user.onboarded else "dashboard")
    old, new = user.email, user.pending_email
    user.email, user.pending_email = new, ""
    user.save(update_fields=["email", "pending_email"])
    mailer.email_changed_notice(old, new, user)
    messages.success(request, "Your email address was updated.")
    return redirect("profile")


@require_POST
def verify_resend(request):
    subject = _verification_subject(request)
    if subject is None:
        return redirect("login")
    user, purpose, email = subject
    wait = otp.resend_wait(otp.current(user, purpose))
    if wait > 0:
        messages.info(request, f"Please wait {wait} more second{'s' if wait != 1 else ''} before asking for another code.")
    elif _send_code(request, user, purpose, email) == "sent":
        messages.success(request, f"A new code is on its way to {services.mask_email(email)}.")
    else:
        messages.error(request, "We could not send a code right now. Please try again shortly.")
    return redirect("verify")


@require_POST
def verify_cancel(request):
    subject = _verification_subject(request)
    if subject is None:
        return redirect("login")
    user, purpose, _ = subject
    if not password_confirmation_valid(request, user):
        return redirect("verify")
    OTPChallenge.objects.filter(user=user, purpose=purpose).delete()
    if purpose == OTPChallenge.EMAIL_CHANGE:
        user.pending_email = ""
        user.save(update_fields=["pending_email"])
        messages.info(request, "Email change cancelled.")
        return redirect("profile")
    request.session.pop(PENDING, None)
    return redirect("register")


# --- Login ----------------------------------------------------------------------------
class LoginView(auth_views.LoginView):
    """Password login that refuses to open a session until the email address is confirmed."""

    def form_valid(self, form):
        user = form.get_user()
        if not user.email_verified:
            self.request.session[PENDING] = user.pk
            status = _send_code(self.request, user, OTPChallenge.SIGNUP, user.email)
            if status == "sent":
                messages.info(self.request, f"Confirm your email first. We sent a new code to {services.mask_email(user.email)}.")
            elif status == "recent":
                messages.info(self.request, "Confirm your email first. A code was sent a moment ago, or ask for a new one below.")
            else:
                messages.error(self.request, "Confirm your email first. We could not send a code, so try the resend button.")
            return redirect("verify")
        return super().form_valid(form)

    def get_default_redirect_url(self):
        return resolve_url("dashboard" if self.request.user.onboarded else "welcome")

    def get_context_data(self, **kwargs):
        return super().get_context_data(google_enabled=supabase.google_enabled(), **kwargs)


# --- Google sign-in (existing, confirmed accounts with a Gmail address only) -----------
def google_start(request):
    if not supabase.google_enabled():
        messages.error(request, "Google sign-in is not available right now.")
        return redirect("login")
    verifier, challenge = supabase.new_pkce_pair()
    request.session["google_verifier"] = verifier
    callback = urljoin(settings.SITE_URL.rstrip("/") + "/", reverse("google_callback"))
    return redirect(supabase.google_authorize_url(callback, challenge))


def google_callback(request):
    verifier = request.session.pop("google_verifier", None)
    code = request.GET.get("code")
    if not (supabase.google_enabled() and verifier and code):
        messages.error(request, "Google sign-in did not complete. Please try again.")
        return redirect("login")
    try:
        info = supabase.exchange_code(code, verifier)
    except supabase.SupabaseError as error:
        if error.status == 404:
            messages.error(
                request,
                "The authentication service could not find the Google sign-in session. Please start again from "
                "ClubHub. If this keeps happening, check the Supabase OAuth configuration.",
            )
        else:
            messages.error(request, "Google sign-in could not be completed. Please try again.")
        return redirect("login")
    email = (info.get("email") or "").strip().lower()
    google_verified = bool(info.get("email_confirmed_at")) or bool((info.get("user_metadata") or {}).get("email_verified"))
    if not google_verified:
        messages.error(request, "Google did not confirm this email address. Verify it with Google, then try again.")
    elif not email.endswith(("@gmail.com", "@googlemail.com")):
        messages.error(request, GMAIL_ONLY_HINT)
    else:
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            messages.error(
                request,
                f"There is no ClubHub account registered with {email}. Create a ClubHub account using this Gmail "
                "address and confirm it before signing in with Google. Google sign-in does not create ClubHub accounts.",
            )
        elif not user.email_verified:
            messages.error(
                request,
                f"The ClubHub account for {email} has not confirmed its email yet. Sign in with your password "
                "and enter the confirmation code first, then try Google sign-in again.",
            )
        elif not user.is_active:
            messages.error(request, f"The ClubHub account for {email} is inactive. Contact the ClubHub team for help.")
        else:
            login(request, user)
            return redirect("dashboard" if user.onboarded else "welcome")
    return redirect("login")


# --- Onboarding and profile --------------------------------------------------------------
def _finish_onboarding(request):
    user = request.user
    user.onboarded = True
    user.save(update_fields=["onboarded"])
    mailer.welcome(user)
    return redirect("dashboard")


@login_required
def welcome(request):
    if request.user.onboarded:
        return redirect("dashboard")
    form = PreferencesForm(request.POST or None, instance=request.user)
    if request.method == "POST":
        if "skip" in request.POST:
            return _finish_onboarding(request)
        if form.is_valid():
            form.save()
            return _finish_onboarding(request)
    return render(request, "clubs/welcome.html", {"form": form})


@login_required
def profile(request):
    user = request.user
    posted = request.POST if request.method == "POST" else None
    info = ProfileForm(posted if posted and "save_info" in posted else None, instance=user)
    prefs = PreferencesForm(posted if posted and "save_prefs" in posted else None, instance=user)
    role_form = RoleChangeForm(user, posted if posted and "change_role" in posted else None)
    deletion = AccountDeletionForm(user, posted if posted and "delete_account" in posted else None)
    if posted and "delete_account" in posted:
        if deletion.is_valid() and password_confirmation_valid(request):
            email = user.email
            try:
                with transaction.atomic():
                    account_actions.transfer_or_delete_owned_clubs(user, deletion)
                    user.delete()
                    transaction.on_commit(lambda: mailer.account_deleted(email))
            except ValueError as error:
                messages.error(request, str(error))
            else:
                logout(request)
                return redirect("home")
    elif posted and "change_role" in posted:
        if role_form.is_valid() and password_confirmation_valid(request):
            new_role = role_form.cleaned_data["role"]
            try:
                with transaction.atomic():
                    if new_role == User.STUDENT and user.led_clubs.exists():
                        account_actions.transfer_or_delete_owned_clubs(user, role_form)
                    user.role = new_role
                    user.save(update_fields=["role"])
            except ValueError as error:
                messages.error(request, str(error))
            else:
                messages.success(request, "Your account role was updated.")
                return redirect("profile")
    elif posted and "save_info" in posted and info.is_valid():
        old_email = User.objects.values_list("email", flat=True).get(pk=user.pk)
        new_email = info.cleaned_data["email"]
        changed = new_email.lower() != old_email.lower()
        saved = info.save(commit=False)
        saved.email = old_email  # the address only changes once the new one is confirmed
        saved.pending_email = new_email if changed else ""
        saved.save()
        if changed:
            status = _send_code(request, saved, OTPChallenge.EMAIL_CHANGE, new_email, respect_cooldown=False)
            if status == "failed":
                messages.error(request, "Your details were saved, but we could not send the code. Use resend on the next page.")
            return redirect("verify")
        messages.success(request, "Your details were saved.")
        return redirect("profile")
    elif posted and "save_prefs" in posted and prefs.is_valid():
        prefs.save()
        messages.success(request, "Your preferences were saved.")
        return redirect("profile")
    memberships = Membership.objects.filter(user=user).select_related("club")
    for item in deletion.owned_clubs:
        if item["field_name"]:
            item["field"] = deletion[item["field_name"]]
    for item in role_form.owned_clubs:
        if item["field_name"]:
            item["field"] = role_form[item["field_name"]]
    return render(request, "clubs/profile.html", {
        "info": info, "prefs": prefs, "memberships": memberships,
        "deletion": deletion, "role_form": role_form,
        "google_enabled": supabase.google_enabled(),
    })
