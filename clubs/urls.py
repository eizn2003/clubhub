from django.contrib.auth import views as auth
from django.urls import path, reverse_lazy

from . import auth_views as account
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("clubs/", views.club_list, name="club_list"),
    path("dashboard/", views.dashboard, name="dashboard"),

    # Accounts: registration, email confirmation, login, Google, onboarding, profile
    path("register/", account.register, name="register"),
    path("verify/", account.verify, name="verify"),
    path("verify/resend/", account.verify_resend, name="verify_resend"),
    path("verify/cancel/", account.verify_cancel, name="verify_cancel"),
    path("login/", account.LoginView.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("auth/google/", account.google_start, name="google_start"),
    path("auth/google/callback/", account.google_callback, name="google_callback"),
    path("welcome/", account.welcome, name="welcome"),
    path("profile/", account.profile, name="profile"),

    # Passwords (Django's built-in views with our templates)
    path("password/forgot/", auth.PasswordResetView.as_view(
        template_name="registration/simple_form.html", success_url=reverse_lazy("password_reset_done"),
        email_template_name="registration/password_reset_email.txt", html_email_template_name="registration/password_reset_email.html",
        subject_template_name="registration/password_reset_subject.txt",
        extra_email_context={"accent": "#1c3fd8", "heading": "Reset your password", "preferences_url": None},
        extra_context={"title": "Reset your password", "intro": "Enter your email and we will send you a link to choose a new password.", "submit": "Send reset link"},
    ), name="password_reset"),
    path("password/forgot/sent/", auth.PasswordResetDoneView.as_view(
        template_name="registration/simple_message.html",
        extra_context={"title": "Check your inbox", "text": "If an account uses that email, a reset link is on its way. It may take a minute to arrive."},
    ), name="password_reset_done"),
    path("password/reset/<uidb64>/<token>/", auth.PasswordResetConfirmView.as_view(
        template_name="registration/simple_form.html", success_url=reverse_lazy("password_reset_complete"),
        extra_context={"title": "Choose a new password", "intro": "Pick something you have not used before.", "submit": "Save new password"},
    ), name="password_reset_confirm"),
    path("password/reset/done/", auth.PasswordResetCompleteView.as_view(
        template_name="registration/simple_message.html",
        extra_context={"title": "Password updated", "text": "You can now log in with your new password.", "cta_url": reverse_lazy("login"), "cta_label": "Log in"},
    ), name="password_reset_complete"),
    path("password/change/", auth.PasswordChangeView.as_view(
        template_name="registration/simple_form.html", success_url=reverse_lazy("password_change_done"),
        extra_context={"title": "Change your password", "intro": "Enter your current password, then choose a new one.", "submit": "Update password"},
    ), name="password_change"),
    path("password/change/done/", auth.PasswordChangeDoneView.as_view(
        template_name="registration/simple_message.html",
        extra_context={"title": "Password changed", "text": "Your password was updated.", "cta_url": reverse_lazy("profile"), "cta_label": "Back to your profile"},
    ), name="password_change_done"),

    # Clubs
    path("clubs/new/", views.club_create, name="club_create"),
    path("clubs/<int:pk>/", views.club_detail, name="club_detail"),
    path("clubs/<int:pk>/edit/", views.club_edit, name="club_edit"),
    path("clubs/<int:pk>/join/", views.club_join, name="club_join"),
    path("clubs/<int:pk>/leave/", views.club_leave, name="club_leave"),
    path("clubs/<int:pk>/leave/cancel/", views.club_leave_cancel, name="club_leave_cancel"),
    path("clubs/<int:pk>/members/", views.club_members, name="club_members"),
    path("clubs/<int:pk>/members/<int:membership_id>/<str:action>/", views.membership_action, name="membership_action"),
    path("clubs/<int:pk>/events/new/", views.event_create, name="event_create"),

    # Events
    path("events/", views.event_list, name="event_list"),
    path("events/<int:pk>/", views.event_detail, name="event_detail"),
    path("events/<int:pk>/edit/", views.event_edit, name="event_edit"),
    path("events/<int:pk>/cancel/", views.event_cancel, name="event_cancel"),
    path("events/<int:pk>/rsvp/", views.event_rsvp, name="event_rsvp"),
    path("events/<int:pk>/unrsvp/", views.event_unrsvp, name="event_unrsvp"),
]
