"""Settings. All environment-specific values come from environment variables or a local .env file."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env_file(path):
    """Minimal .env loader so no extra dependency is needed."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(BASE_DIR / ".env")

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "True").lower() == "true"
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "clubs",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "clubs.User"

# --- Supabase (Postgres) ---------------------------------------------------
# Supabase is the data backend: Django talks to the project's Postgres database.
# Copy the values from Supabase > Project Settings > Database > Connection string.
# If the password is unset or still the placeholder, the app falls back to a local
# SQLite file so it can run and be tested without credentials.
SUPABASE_DB_PASSWORD = os.environ.get("SUPABASE_DB_PASSWORD", "")
USE_SUPABASE = bool(SUPABASE_DB_PASSWORD) and not SUPABASE_DB_PASSWORD.startswith("your-")

if USE_SUPABASE:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": os.environ["SUPABASE_DB_HOST"],
            "PORT": os.environ.get("SUPABASE_DB_PORT", "5432"),
            "NAME": os.environ.get("SUPABASE_DB_NAME", "postgres"),
            "USER": os.environ["SUPABASE_DB_USER"],
            "PASSWORD": SUPABASE_DB_PASSWORD,
            "CONN_MAX_AGE": 0,  # safe with Supabase's pooled connections
            "DISABLE_SERVER_SIDE_CURSORS": True,  # required by the transaction pooler (port 6543)
            "OPTIONS": {"sslmode": "require"},
        }
    }
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

# --- Supabase Auth (email OTP and Google sign-in) -----------------------------
# Supabase Auth delivers and checks one-time codes and handles the Google OAuth round trip.
# Without real values the app falls back to local one-time codes sent through the mail settings below.
SITE_URL = os.environ.get("SITE_URL", "http://127.0.0.1:8000")
SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY", "")
GOOGLE_LOGIN_ENABLED = os.environ.get("GOOGLE_LOGIN_ENABLED", "True").lower() == "true"

OTP_TTL_SECONDS = 300  # a code is valid for 5 minutes
OTP_RESEND_SECONDS = 60  # minimum wait before another code can be requested
OTP_MAX_ATTEMPTS = 5  # wrong guesses allowed per code

# --- Email -------------------------------------------------------------------------
# Notification emails use Django's mail framework over SMTP. Use the same SMTP account you give
# Supabase (Dashboard > Authentication > SMTP Settings) so every message comes from one sender.
# Without a real password, emails are printed to the console instead of being sent.
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
_smtp_ready = bool(EMAIL_HOST_PASSWORD) and not EMAIL_HOST_PASSWORD.startswith("your-")
# Brevo (HTTPS API) wins when its key is set: it works on hosts that block SMTP ports.
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "").strip()
_brevo_ready = bool(BREVO_API_KEY) and not BREVO_API_KEY.startswith("your-")
if _brevo_ready:
    EMAIL_BACKEND = "clubs.brevo_backend.BrevoEmailBackend"
elif _smtp_ready:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
EMAIL_TIMEOUT = 10  # seconds: a slow or blocked mail server can never freeze a page
EMAIL_HOST = os.environ.get("EMAIL_HOST", "smtp.example.com")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "True").lower() == "true"
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "ClubHub <no-reply@example.com>")

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = os.environ.get("DJANGO_TIME_ZONE", "Africa/Kigali")
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "home"

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
