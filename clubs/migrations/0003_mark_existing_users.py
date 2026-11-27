from django.db import migrations


def mark_existing(apps, schema_editor):
    """Accounts that existed before email confirmation was introduced are treated as confirmed."""
    User = apps.get_model("clubs", "User")
    User.objects.all().update(email_verified=True, onboarded=True)


class Migration(migrations.Migration):
    dependencies = [("clubs", "0002_accounts_preferences_otp")]
    operations = [migrations.RunPython(mark_existing, migrations.RunPython.noop)]
