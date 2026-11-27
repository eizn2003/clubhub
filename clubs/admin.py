from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import RSVP, Club, Event, Membership, User


@admin.register(User)
class ClubHubUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("ClubHub", {"fields": ("role", "email_verified", "onboarded", "pending_email", "interests", "notify_events", "notify_suggestions", "notify_reminders")}),
    )
    list_display = ("username", "email", "role", "email_verified", "is_staff")


admin.site.register([Club, Membership, Event, RSVP])
