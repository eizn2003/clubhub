# ClubHub

ClubHub is a web platform where students discover clubs and events on campus, and where club leaders run both. It is a Student Club and Event Manager built with Django, with Supabase as its database and sign-in backend.

This document has two parts. **Part 1** explains what ClubHub does and why each feature is in the project, so you understand the product before touching any code. **Part 2** is the setup guide.

---

# Part 1: Understanding ClubHub

## The problem it solves

On most campuses, clubs live in group chats, posters and word of mouth. A student who wants to join something has to find the right person to ask. A club leader has no reliable list of members, no way to know how many people will turn up to an event, and no easy way to tell everyone when plans change.

ClubHub puts all of that in one place. Students find clubs, ask to join, and reserve places at events. Leaders approve members, post events with a place limit, and see exactly who is coming. Email keeps everyone informed without anyone chasing anyone.

## Who uses it

There are two roles, chosen when someone registers.

- **Student:** browses clubs, requests to join, registers for events, manages their own profile and memberships.
- **Club leader:** everything a student can do, plus creating and running clubs: reviewing join and leave requests, and creating, changing and cancelling events.

A third kind of person, the **site owner**, uses Django's built-in admin at `/admin/` to manage anything directly. It is not part of the everyday product.

A club has exactly one leader, and one leader can run several clubs.

## What you can do, and why each feature exists

### Discovering clubs

Anyone can browse clubs without an account. The club list has search and category filters (academic, arts, faith, community service, sports, technology, other). Each club has a page showing what it is about, who leads it, how many members it has and what events are coming up.

*Why:* discovery is the whole point. Browsing is open so a student can see the value before creating an account.

### Joining a club

A student sends a **join request**. The club leader approves or declines it, and can later remove a member. The student is emailed each time.

*Why:* leaders need control over who is in their club, and students need to know where their request stands. Making membership a request rather than an instant join keeps member lists trustworthy.

### Leaving a club (by request, never directly)

There is deliberately **no "leave" button**. An approved member sends a **leave request** with an optional reason. They stay a member until the leader decides. The leader can let them go or keep them, and both sides are emailed. A student can withdraw their request, and can cancel a pending *join* request at any time.

*Why:* a club leader should not discover that half the members vanished silently. Asking first gives leaders a chance to talk to the person, and it keeps member counts honest.

### Events and registration

Leaders create events with a title, venue, date and time, description and an optional **place limit**. Students register with one click and cancel the registration if their plans change. The event page shows live places taken, and the lists show how many places are left. Leaders see the full attendee list and can edit or cancel an event.

The rules are enforced on the server, not just in the interface:
- An event cannot be created in the past.
- A registration is refused once an event is full. The check locks the event row, so two people cannot both take the last place.
- Nobody can register twice, and nobody can register for a cancelled or finished event.
- A club's own leader does not register for their own events.

*Why:* the place limit and live count solve the real problem leaders have, which is not knowing how many people are coming and having no way to cap it.

### Dashboards

Every user has a dashboard that fits their role. Students see their memberships, upcoming registrations and club suggestions. Leaders also see the clubs they lead, their upcoming events, and a count of requests waiting for review. That count turns yellow when something needs attention, and it includes both join and leave requests.

*Why:* it answers "what do I need to do next?" the moment someone logs in.

### Registering safely: email confirmation

Registration is a form (username, name, email, role, password). Before the account can be used, the person must **confirm their email address** with a 6-digit code sent to it.

- A code is valid for **5 minutes**.
- Each code allows **5 wrong attempts**.
- A new code can be requested at any time after a **60-second** wait, including after an expired code was entered. A new code replaces the old one.
- Logging in before confirming does not open a session. It sends a fresh code and returns the person to the confirmation page.
- An abandoned sign-up never locks the real owner out of their email. Only a *confirmed* account blocks an address.

*Why:* without confirmation, anyone can register with someone else's address, and every email the platform sends (including membership and event emails) could land in the wrong inbox. Confirmation proves the address belongs to the person.

### Setting preferences before the dashboard

Right after confirming their email, new users choose **interests** (club categories) and which emails they want. The step can be skipped, and everything can be changed later from the profile page.

*Why:* interests power the "Suggested for you" section, the welcome email, the weekly suggestions email, and event announcements for categories a person follows. Asking at the start means the platform is useful from the first minute instead of empty.

### The profile page

Users can change their name, username and email, set their preferences, change their password, and see all their clubs with their status (member, request pending, leave requested). Changing an email address is not instant: the new address must be confirmed with a code, and the old address receives a security notice once the change completes. Users can also change between Student and Club leader from this page. Changing from leader to student requires transferring each club with an active, approved member to one of those members; each new owner is automatically promoted to Club leader. A club with no eligible active member is permanently deleted, including its memberships, pending requests and events.

Users can permanently delete their account here as well. Club leaders follow the same ownership-transfer rules; clubs without an eligible member are deleted along with their related data. The deleted address receives a confirmation email and the user is signed out automatically. Destructive actions use a custom confirmation dialog and require the user's current ClubHub password. This applies to account deletion, role changes, event cancellation or registration cancellation, membership removal or decline, decisions on leave requests, and withdrawal of pending join/leave requests.

*Why:* people need to keep their details correct, and an email change is a sensitive action, so it must prove the new address is real and warn the old one.

### Signing in with Google

After registering with a Gmail address, a person can use **Continue with Google** on the login page. It only works for accounts that **already exist, have a confirmed email, and use a Gmail address**. Google sign-in never creates an account. Registration stays manual.

*Why:* it is faster than typing a password, but keeping registration manual means every account goes through the same role choice, confirmation and onboarding.

### Forgotten passwords

A "Forgot your password?" link sends a single-use reset link by email, using Django's built-in, well-tested mechanism.

*Why:* any app with passwords needs a recovery route, and it is another practical use of email.

### Email: keeping everyone informed

Email is how ClubHub reaches people when they are not looking at the site. It comes in two kinds.

**Transactional messages** (sent regardless of notification preferences; delivery still depends on the configured provider):

| Email | Sent to |
|---|---|
| Confirmation code | Someone registering or changing their email; sent by Supabase Auth when configured, otherwise by Django's email backend |
| Welcome (with suggested clubs) | A new user after the preferences step |
| Join request sent | The student, as a receipt |
| New join request | The club leader |
| Approved / declined / removed | The student |
| Leave request sent / received / decided | The student and the leader |
| Registration confirmation, with a calendar file attached | The student who registered |
| Event details changed / event cancelled | Everyone registered for it |
| Email address changed (security notice) | The old address |
| Password reset | The account owner |
| Account permanently deleted | The deleted account's email address |

**Preference-controlled mail**:

| Email | Sent to |
|---|---|
| New event | Active, verified members who enabled event emails, plus opted-in users whose interests include the club's category |
| Event reminder, within 24 hours | Active, verified registrants who enabled reminders |
| Club suggestions, weekly | Active, verified, onboarded users who enabled suggestions and have matching clubs they have not joined |

*Why:* codes and confirmations are part of the action itself, so the app attempts delivery regardless of notification preferences. Announcements and suggestions are optional, so users control them. The calendar file on registration emails lets people add the event to their phone in one tap. Delivery failures for Django-generated messages are logged; they do not undo the action that triggered the email.

### The look of the product

ClubHub looks like a **campus noticeboard**: flat colour blocks, thick ink rules, big date numerals, and a geometric pattern that gives each club its own colour identity automatically. The interface is responsive from phone to desktop, with considered empty states, confirmation dialogs for destructive actions, loading states on buttons, and styled error pages.

*Why:* a platform people are proud to use gets used. The design is meant to feel like a distinct place rather than a generic form app.

## How it is built, and why

### The stack

ClubHub uses a deliberately small stack: **Django**, **Supabase**, **Django templates**, **HTML**, **CSS** and **vanilla JavaScript**. There is no frontend framework, no build step, and no email service SDK. Python dependencies are Django, a PostgreSQL driver, and Gunicorn for deployment; email and Supabase API calls use Python's standard library. Fonts are bundled with the project (Bricolage Grotesque and Public Sans, both under the SIL Open Font License; their licence files are in `static/fonts/`), so pages make no outside font requests.

### What Supabase does, and does not do

**Email backend in this project:** Django-generated mail uses Brevo's HTTPS API whenever `BREVO_API_KEY` is a real key. SMTP is used only when Brevo is not configured and `EMAIL_HOST_PASSWORD` is real; without either, Django prints messages to the console. Supabase Auth OTP delivery is separate and uses the SMTP settings configured inside Supabase; the Brevo API key does not configure Supabase Auth.

Supabase plays three roles:

1. **Database.** Django talks to your Supabase Postgres database through its normal ORM. Supabase is the data backend; the data model is ordinary Django.
2. **One-time codes.** When Supabase Auth is configured, it emails and checks confirmation codes. Otherwise, ClubHub generates and checks codes locally and sends them through Django's email backend.
3. **Google sign-in.** Supabase Auth runs the Google OAuth round trip (with PKCE). Your Google client ID and secret live in Supabase, not in this project.

### Works without any keys

If you have not filled in real credentials, ClubHub still runs: it uses a local SQLite file, prints emails to the console, sends and checks one-time codes itself, and hides the Google button. This makes it easy to try the project, and it is what the tests use. The rules (5-minute expiry, attempt limit, resend wait) are enforced by ClubHub in both modes, so behaviour is identical.

### The data model

| Model | What it holds |
|---|---|
| `User` | Role, confirmed-email flag, onboarding flag, interests, email preferences, pending new email |
| `Club` | Name, category, description, and its one leader |
| `Membership` | A user in a club: pending or approved, plus any leave request and its reason |
| `Event` | Belongs to a club: venue, time, optional place limit, cancelled flag, reminder marker |
| `RSVP` | A user registered for an event (unique per user and event) |
| `OTPChallenge` | The active confirmation challenge for a user: attempts and age (local mode stores the code as a keyed hash; Supabase mode delegates it to Supabase Auth) |

### Security in brief

- User-initiated changes to data use POST requests protected by CSRF, and every leader action checks that the person leads that club.
- Confirmation codes are single-use, expire in 5 minutes, and are limited to 5 attempts. In local mode a code is stored only as an HMAC.
- Registering never opens a session. Only a confirmed code does.
- Google sign-in uses PKCE, never creates accounts, requires a confirmed Gmail account, and requires Google to report the email as verified.
- An email change must be confirmed at the new address and is announced to the old one.
- The `supabase/enable_rls.sql` script turns on Row Level Security for every table so Supabase's public Data API cannot read them. Django connects as the database owner and is unaffected.
- Secrets live in `.env`, which is git-ignored.

### Project layout

```
config/               settings.py (all environment-based) and root URLs
clubs/                the single app
  models.py           data model
  views.py            clubs, memberships, events, dashboard
  auth_views.py       registration, code confirmation, login, Google, onboarding, profile
  supabase.py         the only module that talks to Supabase Auth
  otp.py              code rules: expiry, attempts, resend wait
  mailer.py           every email, built from one shared layout
  services.py         suggestions, event audiences, calendar files
  forms.py, urls.py, admin.py, tests*.py
  management/commands/send_event_reminders.py, send_club_suggestions.py
templates/            pages, partials and email layouts
static/               css/app.css, js/app.js, fonts/
supabase/             enable_rls.sql, email_templates/otp.html
```

---

# Part 2: Setup

## What you need

- Python 3.10 or newer
- A Supabase project (free tier is fine)
- An email provider account only if you want to send real emails (Brevo API or any SMTP provider)
- A Google Cloud project, only if you want Google sign-in

You can start with none of the accounts and add them one at a time, because the app falls back to local mode.

## 1. Run it locally (no accounts needed)

```bash
python -m venv .venv
# Windows:   .venv\Scripts\activate
# Mac/Linux: source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env
python manage.py migrate
python manage.py createsuperuser    # optional, for /admin/
python manage.py runserver
```

Open http://127.0.0.1:8000. Registration codes and emails are printed in the terminal where `runserver` is running.

Run the tests any time with `python manage.py test` (90+ tests; no external accounts or live services are needed).

## 2. Connect the Supabase database

In Supabase, open **Project Settings, Database, Connection string** and copy the details into `.env`:

```
SUPABASE_DB_HOST=...
SUPABASE_DB_PORT=5432
SUPABASE_DB_NAME=postgres
SUPABASE_DB_USER=postgres.<your-project-ref>
SUPABASE_DB_PASSWORD=<your database password>
```

Use the **Session pooler** details. Supabase's direct connection uses IPv6 by default, which many home networks cannot reach, while the pooler works everywhere. The Transaction pooler (port 6543) also works.

For a brand-new database, create the tables:

```bash
python manage.py migrate
```

If this database already contains ClubHub/Django tables and `migrate` stops with
`relation "django_content_type" already exists`, Django's migration ledger may be
empty even though the schema is present. Do not drop tables or run a blanket
`--fake`. First back up the database and inspect the migration history and plan:

```bash
python manage.py showmigrations
python manage.py migrate --plan
```

For an existing database whose tables, columns, and constraints have been checked
against this project's migrations, record the existing schema migrations as applied
without running their SQL, then let Django run any remaining data migrations:

```bash
python manage.py migrate --fake-initial
python manage.py migrate contenttypes --fake
python manage.py migrate auth --fake
python manage.py migrate admin --fake
python manage.py migrate sessions --fake
python manage.py migrate clubs 0002_accounts_preferences_otp --fake
python manage.py migrate
python manage.py showmigrations
```

`--fake-initial` only checks for initial tables; it does not verify columns or
constraints. The later `--fake` commands also only update Django's migration ledger,
not the schema, so use them only after independently confirming all schema details
match the migrations. The final `migrate` applies pending migrations normally. In particular,
`clubs.0003_mark_existing_users` marks existing accounts as email-verified and
onboarded; check this data migration before running it if the database contains
accounts that still need confirmation or onboarding. If any schema check or migration
fails, stop rather than trying more fake migrations.

Open the Supabase **SQL editor**, paste the contents of `supabase/enable_rls.sql`, and run it. Run it again **after every future migration that adds a table**, since new tables start unprotected. Running it twice is harmless.

> If `SUPABASE_DB_PASSWORD` is empty or still starts with `your-`, Django quietly uses the local SQLite file instead. If nothing appears in Supabase after migrating, check this first.

## 3. Connect Supabase Auth (confirmation codes)

1. In `.env`, set `SUPABASE_URL` and `SUPABASE_ANON_KEY` from **Project Settings, API**, and set `SITE_URL` to the address you open in your browser (for example `http://127.0.0.1:8000`).
2. In Supabase, open **Authentication, Providers, Email** and set **Email OTP Expiration** to `300`.
3. Open **Authentication, Emails, Templates**. Paste the contents of `supabase/email_templates/otp.html` into **both** "Confirm signup" and "Magic Link". New and existing addresses use different templates. Set the subject of both to `Your ClubHub code: {{ .Token }}`.

## 4. Set up outgoing email (Brevo API or SMTP)

For Django-generated mail, choose one of the following providers. Brevo takes priority if its key is configured; use SMTP only as the fallback.

### Brevo API

1. Create a Brevo v3 API key and set `BREVO_API_KEY` in `.env`. Do not use a Brevo SMTP key.
2. Verify the sender address used by `DEFAULT_FROM_EMAIL` in Brevo.
3. If IP restrictions are enabled for the key/account, allow the application's **public outbound IP address**. On a hosted app, use the egress IP reported by the host; it may differ from your computer and may change. Do not enter `0.0.0.0` as a wildcard: it is not an allow-all address for Brevo's API-key IP restrictions. Remove the restriction if appropriate, or allowlist the actual stable egress IP.
4. Restart the app after changing environment variables.

### SMTP fallback

Leave `BREVO_API_KEY` empty or at its placeholder value.

Supabase does not provide SMTP credentials. They come from an email provider. The quickest option is a Gmail App Password:

1. In your Google Account, turn on **2-Step Verification** (Security).
2. Search "App passwords", create one named "ClubHub", and copy the 16 characters it shows. **Remove the spaces** when you paste it.
3. Fill the same values in two places.

In `.env`:

```
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=you@gmail.com
EMAIL_HOST_PASSWORD=<the 16-character app password>
EMAIL_USE_TLS=True
DEFAULT_FROM_EMAIL=ClubHub <you@gmail.com>
```

In Supabase, **Authentication, Emails, SMTP Settings**: enable custom SMTP and enter sender email = your Gmail address, sender name = `ClubHub`, host = `smtp.gmail.com`, port = `587`, username = your Gmail address, password = the App Password.

Gmail allows roughly 500 emails a day, which is plenty for a project like this. For a larger audience, use a transactional provider's SMTP details instead (the setup is the same). Until you enable custom SMTP, Supabase's built-in sender only delivers to your own team's addresses, so you can still test with your own email.

## 5. Set up Google sign-in (optional)

The Google button appears on the login page only when `SUPABASE_URL` and `SUPABASE_ANON_KEY` are set and `GOOGLE_LOGIN_ENABLED=True`.

**In Google Cloud** (console.cloud.google.com):

1. Create a project, then open **Google Auth Platform** and click **Get started**. Set the app name to `ClubHub`, add your email as the support and contact address, and choose **External** as the audience.
2. Under **Data Access**, add exactly three scopes: `openid`, `.../auth/userinfo.email` and `.../auth/userinfo.profile`. These are the basic ones and need no Google review.
3. Under **Clients**, create a **Web application** client. In **Authorized redirect URIs**, add the **Supabase** callback (not your Django address):
   ```
   https://<your-project-ref>.supabase.co/auth/v1/callback
   ```
4. Copy the **Client ID** and **Client secret**.
5. New apps start in **Testing**. Either add your Gmail accounts under **Audience, Test users**, or publish the app.

**In Supabase:**

1. **Authentication, Providers, Google**: switch it on and paste the Client ID and secret.
2. Set the deployed app's `SITE_URL` environment variable to its public HTTPS origin (for example `https://clubhub.example.com`, with no path or trailing slash), then restart/redeploy the app. Do not rely on the localhost value in `.env.example` for production.
3. **Authentication, URL Configuration**: set **Site URL** to the same production app origin and add the exact `<SITE_URL>/auth/google/callback/` URL to **Redirect URLs**. If the `redirect_to` URL sent by Django is not allowed, Supabase may fall back to its Site URL.
4. Google Cloud's authorized redirect URI remains the Supabase callback (shown above), not the ClubHub app URL. Supabase handles the Google return, then redirects to ClubHub.

Use the same host and scheme in all three places: deployed `SITE_URL`, Supabase Site URL/Redirect URLs, and the URL used to open the deployed app. `127.0.0.1`, `localhost`, and the production domain are different hosts.

The client secret is a password. Never commit it or share it.

**To test:** register with a Gmail address, confirm the code, log out, then click **Continue with Google** on the login page.

## 6. Scheduled emails

Two commands send the emails that are not triggered by a click. Run them from cron, Windows Task Scheduler, or your host's scheduler.

```bash
python manage.py send_event_reminders    # hourly: reminds registrants about events within 24 hours, once per event
python manage.py send_club_suggestions   # weekly: clubs matching a user's interests, at most one email a week per user
```

Both remember that an event or user was processed, so repeated runs do not resend the same reminder or suggestion immediately. They record the attempt even if the email provider fails; delivery failures are logged and are not automatically retried.

## 7. Going live

- Set `DJANGO_DEBUG=False`, a long random `DJANGO_SECRET_KEY`, and `DJANGO_ALLOWED_HOSTS` to your domain. If you use HTTPS (you should), also set `DJANGO_CSRF_TRUSTED_ORIGINS=https://your-domain`.
- Set `SITE_URL` to your public address, and update the Redirect URLs in Supabase to match.
- With debug off, ClubHub serves its own `static/` folder, so pages stay styled with no extra setup. For a busy site, serve `/static/` from your web server or a CDN instead.
- Emails are sent while a request is being handled. That is fine for club-sized audiences. If you ever email thousands of people at once, move sending to a background worker.

## Environment variables

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Signs sessions and, in local mode, code hashes. Keep it secret. |
| `DJANGO_DEBUG` | `True` while developing, `False` in production. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames the site may be served on. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Your HTTPS origins, when deployed. |
| `DJANGO_TIME_ZONE` | Defaults to `Africa/Kigali`. |
| `SUPABASE_DB_HOST`, `_PORT`, `_NAME`, `_USER`, `_PASSWORD` | Supabase Postgres connection. Without a real password, SQLite is used. |
| `SITE_URL` | Public address, used in email links and the Google callback. |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY` | Turns on Supabase for codes and Google sign-in. |
| `GOOGLE_LOGIN_ENABLED` | `True` to show the Google button (needs the two values above). |
| `BREVO_API_KEY` | Optional Brevo v3 API key. When real, it takes priority for Django-generated email. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` | SMTP fallback for Django-generated email when Brevo is not configured. Without a real password, emails print to the console. |
| `DEFAULT_FROM_EMAIL` | The sender shown on every email. |

## Troubleshooting

**Pages look like plain unstyled HTML.** The browser could not load `/static/css/app.css`. Open that address directly to check. Make sure you are running from the project folder, do a hard refresh (Ctrl+F5), and check `DJANGO_DEBUG` in `.env`.

**The confirmation code never arrives.** Check spam. In local mode the code is printed in the terminal, not emailed. With Supabase, confirm custom SMTP is enabled and saved (the built-in sender only reaches your team), and that the template contains `{{ .Token }}`. If Gmail rejects the login, use the App Password with no spaces, your full Gmail address as the username, and keep 2-Step Verification on.

**Django-generated email does not arrive through Brevo.** Check the app server logs for `Email delivery failed` and the Brevo API response. An IP authorization error means the key/account restriction does not include the app's public outbound IP; `0.0.0.0` is not a wildcard. Also check that `BREVO_API_KEY` is a real Brevo v3 API key and that `DEFAULT_FROM_EMAIL` uses a verified sender. Surrounding whitespace on the API key is trimmed, but embedded line breaks are rejected. If logs contain an API key, rotate it in Brevo immediately. Brevo API configuration does not affect OTPs sent by Supabase Auth.

**The code says it has expired.** Codes last 5 minutes. Use "Send a new code" on the confirmation page.

**The Google button does not appear.** `SUPABASE_URL` and `SUPABASE_ANON_KEY` must be real values (not starting with `your-`), and `GOOGLE_LOGIN_ENABLED` must be `True`. Restart the server after changing `.env`.

**Google says "redirect_uri_mismatch".** The redirect URI in Google Cloud must be exactly the Supabase callback ending in `/auth/v1/callback`.

**Google sign-in returns to the login page with an error.** The person needs an existing, confirmed account that uses that exact Gmail address. Google never creates accounts.

**Nothing shows up in Supabase after migrating.** The database password is probably missing or still a placeholder, so Django used SQLite. Check `SUPABASE_DB_PASSWORD`.