from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.urls import reverse
from django.utils import timezone


ACCENT_COUNT = 5  # number of colour identities used by tiles in the UI


class User(AbstractUser):
    STUDENT = "student"
    LEADER = "leader"
    ROLE_CHOICES = [(STUDENT, "Student"), (LEADER, "Club leader")]

    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=STUDENT)
    email_verified = models.BooleanField(default=False)
    onboarded = models.BooleanField(default=False)
    pending_email = models.EmailField(blank=True)
    # Preferences: interests are Club category keys; they drive suggestions and event emails.
    interests = models.JSONField(default=list, blank=True)
    notify_events = models.BooleanField(default=True)
    notify_suggestions = models.BooleanField(default=True)
    notify_reminders = models.BooleanField(default=True)
    suggestions_sent_at = models.DateTimeField(null=True, blank=True)

    def save(self, *args, **kwargs):
        if self.is_superuser:  # site owners created with createsuperuser skip verification and onboarding
            self.email_verified = True
            self.onboarded = True
        super().save(*args, **kwargs)

    @property
    def uses_gmail(self):
        return self.email.lower().endswith(("@gmail.com", "@googlemail.com"))

    @property
    def is_leader(self):
        return self.role == self.LEADER

    @property
    def display_name(self):
        return self.get_full_name() or self.username

    @property
    def initials(self):
        parts = [self.first_name[:1], self.last_name[:1]]
        return ("".join(parts) or self.username[:2]).upper()

    @property
    def accent(self):
        return (self.pk or 0) % ACCENT_COUNT


class Club(models.Model):
    CATEGORY_CHOICES = [
        ("academic", "Academic"),
        ("arts", "Arts and culture"),
        ("faith", "Faith and community"),
        ("service", "Community service"),
        ("sports", "Sports"),
        ("technology", "Technology"),
        ("other", "Other"),
    ]

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField()
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="other")
    leader = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="led_clubs")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("club_detail", args=[self.pk])

    @property
    def member_count(self):
        return self.memberships.filter(status=Membership.APPROVED).count()

    @property
    def accent(self):
        return (self.pk or 0) % ACCENT_COUNT

    @property
    def initial(self):
        return self.name[:1].upper()


class Membership(models.Model):
    PENDING = "pending"
    APPROVED = "approved"
    STATUS_CHOICES = [(PENDING, "Pending"), (APPROVED, "Approved")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="memberships")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    # Members cannot leave on their own: they ask, and the club leader decides.
    leave_requested_at = models.DateTimeField(null=True, blank=True)
    leave_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "club"], name="unique_membership")]

    @property
    def wants_to_leave(self):
        return self.status == self.APPROVED and self.leave_requested_at is not None

    def __str__(self):
        return f"{self.user} in {self.club} ({self.status})"


class Event(models.Model):
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="events")
    title = models.CharField(max_length=150)
    description = models.TextField()
    venue = models.CharField(max_length=150)
    starts_at = models.DateTimeField()
    capacity = models.PositiveIntegerField(null=True, blank=True, help_text="Leave empty for no limit.")
    is_cancelled = models.BooleanField(default=False)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["starts_at"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("event_detail", args=[self.pk])

    @property
    def is_past(self):
        return self.starts_at < timezone.now()

    @property
    def attendee_count(self):
        # Lists annotate rsvp_total to avoid one query per event.
        if hasattr(self, "rsvp_total"):
            return self.rsvp_total
        return self.rsvps.count()

    @property
    def fill_percent(self):
        if not self.capacity:
            return 0
        return min(100, round(self.attendee_count * 100 / self.capacity))

    @property
    def is_full(self):
        return self.capacity is not None and self.attendee_count >= self.capacity

    @property
    def spots_left(self):
        return None if self.capacity is None else max(self.capacity - self.attendee_count, 0)


class RSVP(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="rsvps")
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="rsvps")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "event"], name="unique_rsvp")]


class OTPChallenge(models.Model):
    """One active one-time code per user and purpose. In local mode code_hash holds an HMAC of the code;
    when Supabase Auth delivers and checks the code, code_hash stays empty."""

    SIGNUP = "signup"
    EMAIL_CHANGE = "email_change"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="otp_challenges")
    purpose = models.CharField(max_length=20)
    email = models.EmailField()
    code_hash = models.CharField(max_length=64, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def age_seconds(self):
        return (timezone.now() - self.created_at).total_seconds()
