# EduGo Tracker: notes for Claude Code

Django 5.2, server-rendered. See README.md.

- Every Profile, Application, checklist, statement and student-added listing belongs to one user; cross-account access is 404. New data = owner filter + a test.
- Listings with no owner are the shared, admin-made catalogue. Never invent universities, fees or deadlines.
- Public pages show shared rows only. Every fact in `tracker/data/` comes from the official page in its source link; never fill a blank from memory.
- Unknown requirements stay unknown: no GPA-scale or currency conversion.
- User-supplied URLs go through `tracker/services/netguard.py`.
- Statement versions are immutable; flagged AI drafts stay locked until the person approves (never an AI client).
- No third-party CSS, script or font hosts. No secrets in logs or pages.
- `python manage.py test`
