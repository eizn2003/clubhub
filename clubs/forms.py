from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from .models import Club, Event, Membership, User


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
        # Only a confirmed account blocks an address; an abandoned sign-up must not lock its real owner out.
        if User.objects.filter(email__iexact=email, email_verified=True).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email_verified = False
        if commit:
            User.objects.filter(email__iexact=user.email, email_verified=False).delete()
            user.save()
        return user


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
        fields = ("title", "venue", "starts_at", "capacity", "description")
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


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("first_name", "last_name", "email"):
            self.fields[name].required = True
        self.fields["email"].help_text = "Changing your email means confirming the new address with a code."

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email, email_verified=True).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email


class PreferencesForm(forms.ModelForm):
    interests = forms.MultipleChoiceField(
        choices=Club.CATEGORY_CHOICES, widget=forms.CheckboxSelectMultiple, required=False, label="Interests"
    )

    class Meta:
        model = User
        fields = ("interests", "notify_events", "notify_suggestions", "notify_reminders")


class ClubOwnershipForm(forms.Form):
    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.owned_clubs = []
        clubs = user.led_clubs.all()
        for club in clubs:
            eligible = Membership.objects.filter(
                club=club, status=Membership.APPROVED, user__is_active=True
            ).exclude(user=user).select_related("user")
            field_name = f"ownership_{club.pk}"
            if eligible.exists():
                self.fields[field_name] = MembershipChoiceField(
                    queryset=eligible,
                    empty_label="Choose a new club leader",
                    label=f"New leader for {club.name}",
                )
                self.owned_clubs.append({
                    "club": club, "field_name": field_name, "field": self[field_name],
                })
            else:
                self.owned_clubs.append({"club": club, "field_name": None})


class AccountDeletionForm(ClubOwnershipForm):
    confirm_deletion = forms.BooleanField(
        required=True, label="I understand that this action is permanent."
    )

    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)
        for item in self.owned_clubs:
            if item["field_name"]:
                self.fields[item["field_name"]].required = True


class RoleChangeForm(ClubOwnershipForm):
    role = forms.ChoiceField(choices=User.ROLE_CHOICES, label="Account role")

    def __init__(self, user, *args, **kwargs):
        bound_data = args[0] if args else kwargs.get("data")
        role = bound_data.get("role") if bound_data is not None else user.role
        super().__init__(user, *args, **kwargs)
        self.fields["role"].initial = user.role
        if user.led_clubs.exists() and role == User.STUDENT:
            for item in self.owned_clubs:
                if item["field_name"]:
                    self.fields[item["field_name"]].required = True


class MembershipChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, membership):
        return membership.user.display_name


class OTPForm(forms.Form):
    code = forms.CharField(max_length=12, label="Confirmation code")

    def clean_code(self):
        digits = "".join(ch for ch in self.cleaned_data["code"] if ch.isdigit())
        if len(digits) != 6:
            raise forms.ValidationError("Enter the 6-digit code from your email.")
        return digits


class LeaveRequestForm(forms.Form):
    reason = forms.CharField(max_length=300, required=False)
