from django.contrib import messages


def password_confirmation_valid(request, user=None):
    user = user or (request.user if request.user.is_authenticated else None)
    if user and user.check_password(request.POST.get("password_confirmation", "")):
        return True
    messages.error(request, "Enter your current ClubHub password to confirm this action.")
    return False
