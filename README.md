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

Required columns: `university,name,country,level` (`bachelor|master|phd|diploma`). For scholarships: `name,country`. `python manage.py check_pages` rechecks every listed page.

## MCP

`EDUGO_USER=<username> python mcp_server.py` (stdio): list applications, upcoming dates, check requirements, add a note.

## Tests

`python manage.py test`

## Not built yet

Email confirmation and password reset, email reminders, visa step tracking, Google sign-in, deployment files, mobile app.
