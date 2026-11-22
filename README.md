# Student Club and Event Manager

Django + Supabase (Postgres) + Django templates, HTML, CSS and vanilla JavaScript.

## Run locally
```
pip install -r requirements.txt
cp .env.example .env        # then edit .env
python manage.py migrate
python manage.py createsuperuser   # optional, for /admin/
python manage.py runserver
python manage.py test              # 18 quick tests
```
With no real `SUPABASE_DB_PASSWORD`, the app uses a local SQLite file so it runs without credentials.

## Connect Supabase
1. In Supabase open Project Settings > Database > Connection string.
2. Put host, port, user and password into `.env` (`SUPABASE_DB_*`). Use the Session pooler (port 5432) or Direct connection; the Transaction pooler (port 6543) also works.
3. Run `python manage.py migrate` to create the tables in your project.
4. Run `supabase/enable_rls.sql` once in the Supabase SQL editor so the tables are not readable through Supabase's public Data API. Django is unaffected.

## Roles
- **Student**: browse clubs, request to join, register for events.
- **Club leader**: create clubs, approve or decline members, create, edit and cancel events, see attendees.
Role is chosen at registration. Django admin (`/admin/`) is for the site owner.

## Layout
`config/` settings and root URLs, `clubs/` the only app (models, forms, views, tests), `templates/`, `static/`, `supabase/`.
