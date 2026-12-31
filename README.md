# EduGo Tracker

A self-hosted application tracker for students applying to study abroad. Part of [EduGo24](https://edugo24.com).

## What it does

- Shortlist programmes and scholarships: from the shared catalogue, or add your own from the official page.
- "Do you qualify?": GPA, English score, budget and nationality against what is listed. Unknown stays unknown; scales and currencies are never converted.
- "Is it still open?": checks the official page.
- Upload documents once (PDF, Word, JPG, PNG) and reuse them across applications.
- Document checklist per application, deadlines, offer reply dates, `.ics` calendar download.
- Statement of purpose: an outline, or a draft from your own AI key (any OpenAI-compatible service). Numbers and names not found in your profile lock the draft until you approve it. Versions are never overwritten.
- Compare offers by yearly cost, per currency.
- Export or delete your data. A small MCP server for AI assistants.

It never applies for you, and it is not visa or immigration advice.

Uploads are stored in `media/` (`EDUGO_MEDIA`). Back it up with the database.

## Public pages (no account)

Scholarships, country visa guides, listed programmes, a "which scholarships fit me?" check and a cost calculator, with `robots.txt` and a sitemap. The shipped data (`tracker/data/`) was read from official pages on 17 December 2026: visa guides for 10 countries and 13 scholarships. Some government sites refuse automated reading, so blanks mean "not read", never "none". Recheck it regularly and edit it in `/admin/`.

## For members

Personal matches, saved scholarships, visa checklists, tasks, referees and contacts, and (with a mail server) password reset and deadline reminders: set `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EDUGO_SITE_URL`, and run `python manage.py send_reminders` daily.

The EduGo24 name and logo (`static/brand/`) belong to EduGo24 and are not covered by the Apache-2.0 licence. Replace them if you run your own copy.

## Backups

`deploy/backup.sh` takes a consistent copy of the database (SQLite's online backup, integrity-checked) and, once anyone has uploaded documents, the uploads, into `~/edugo-tracker-backups`, with a copy of `.env` (it holds the secret key). Run it nightly from cron on the server, for example `15 3 * * * /home/<you>/edugo-tracker/deploy/backup.sh >> ~/edugo-tracker-backups/backup.log 2>&1`. It keeps 14 days and locks the files to your account.

Restore: stop the app (`docker compose stop`), copy the chosen `db-*.sqlite3` over `/data/db.sqlite3` in the volume (for example `docker compose cp db-XXXX.sqlite3 edugo-tracker:/data/db.sqlite3`, then start it), and unpack `media-*.tar.gz` into `/data`. Backups on the same machine do not survive losing that machine: also copy the folder somewhere else.

## Run it

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py createsuperuser
.venv\Scripts\python manage.py runserver 127.0.0.1:8020 --insecure
```

`--insecure` lets the development server serve the stylesheet with debug off. For a real server, run `collectstatic` and use gunicorn, and set `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` and `DJANGO_HTTPS=1`.

Try it with fictional data: `python manage.py seed_demo` (never on a real site).

## Filling the catalogue

The catalogue starts **empty**: there is no automatic programme search. Add entries in `/admin/`, or import a CSV whose headers are the field names:

```powershell
.venv\Scripts\python manage.py import_catalogue programmes programmes.csv
```

Required columns: `university,name,country,level` (`bachelor|master|phd|diploma`). For scholarships: `name,country`. `python manage.py check_pages` rechecks every listed page; schedule it weekly.

## MCP

`EDUGO_USER=<username> python mcp_server.py` (stdio): list applications, upcoming dates, check requirements, add a note.

## Tests

`python manage.py test`

## Not built yet

Automatic programme search, AI chat, CV builder, two-step login, Google sign-in, mobile app.
