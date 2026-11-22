from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from .models import Club, Event, User


class RegisterForm(UserCreationForm):
    ROLE_CHOICES = [(User.STUDENT, "Student"), (User.LEADER, "Club leader")]
    role = forms.ChoiceField(choices=ROLE_CHOICES, initial=User.STUDENT, help_text="Club leaders can create clubs and events.")

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "role")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        self.fields["email"].required = True

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class ClubForm(forms.ModelForm):
    class Meta:
        model = Club
        fields = ("name", "category", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}


class EventForm(forms.ModelForm):
    starts_at = forms.DateTimeField(
        label="Date and time",
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"],
    )

    class Meta:
        model = Event
        fields = ("title", "starts_at", "venue", "capacity", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}

    def clean_starts_at(self):
        value = self.cleaned_data["starts_at"]
        changed = not self.instance.pk or "starts_at" in self.changed_data
        if changed and value < timezone.now():
            raise forms.ValidationError("The event must start in the future.")
        return value

    def clean_capacity(self):
        value = self.cleaned_data.get("capacity")
        if value is not None and value < 1:
            raise forms.ValidationError("Capacity must be at least 1, or left empty for no limit.")
        if value is not None and self.instance.pk and value < self.instance.attendee_count:
            raise forms.ValidationError(f"{self.instance.attendee_count} people have already registered; capacity cannot be lower.")
        return value
