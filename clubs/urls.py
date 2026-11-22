from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("clubs/", views.club_list, name="club_list"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("register/", views.register, name="register"),
    path("login/", auth_views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("clubs/new/", views.club_create, name="club_create"),
    path("clubs/<int:pk>/", views.club_detail, name="club_detail"),
    path("clubs/<int:pk>/edit/", views.club_edit, name="club_edit"),
    path("clubs/<int:pk>/join/", views.club_join, name="club_join"),
    path("clubs/<int:pk>/leave/", views.club_leave, name="club_leave"),
    path("clubs/<int:pk>/members/", views.club_members, name="club_members"),
    path("clubs/<int:pk>/members/<int:membership_id>/<str:action>/", views.membership_action, name="membership_action"),
    path("clubs/<int:pk>/events/new/", views.event_create, name="event_create"),
    path("events/", views.event_list, name="event_list"),
    path("events/<int:pk>/", views.event_detail, name="event_detail"),
    path("events/<int:pk>/edit/", views.event_edit, name="event_edit"),
    path("events/<int:pk>/cancel/", views.event_cancel, name="event_cancel"),
    path("events/<int:pk>/rsvp/", views.event_rsvp, name="event_rsvp"),
    path("events/<int:pk>/unrsvp/", views.event_unrsvp, name="event_unrsvp"),
]
