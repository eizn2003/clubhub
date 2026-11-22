from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import RSVP, Club, Event, Membership, User

admin.site.register(User, UserAdmin)
admin.site.register([Club, Membership, Event, RSVP])
