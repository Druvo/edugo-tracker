#!/bin/sh
# Nightly backup of EduGo Tracker: a consistent copy of the database plus the uploaded files.
# Keeps 14 days. Run from cron on the server that runs the containers. Exits non-zero (and says why) on any problem.
set -eu
APP="$HOME/edugo-tracker"
OUT="$HOME/edugo-tracker-backups"
KEEP_DAYS=14
DOCKER=/usr/bin/docker
stamp=$(date +%Y%m%d-%H%M%S)

umask 077
mkdir -p "$OUT"
cd "$APP"

# 1. Database: SQLite's own online backup (safe while the app is running), then an integrity check of the copy.
$DOCKER compose exec -T edugo-tracker python - <<'PY'
import sqlite3
src = sqlite3.connect("/data/db.sqlite3")
dst = sqlite3.connect("/data/backup.sqlite3")
src.backup(dst)
result = dst.execute("PRAGMA integrity_check").fetchone()[0]
dst.close()
src.close()
if result != "ok":
    raise SystemExit("integrity check failed: " + result)
PY
$DOCKER compose cp edugo-tracker:/data/backup.sqlite3 "$OUT/db-$stamp.sqlite3"
chmod 600 "$OUT/db-$stamp.sqlite3"
$DOCKER compose exec -T edugo-tracker rm -f /data/backup.sqlite3

# 2. Uploaded documents (only if anyone has uploaded something yet).
if $DOCKER compose exec -T edugo-tracker test -d /data/media; then
    $DOCKER compose exec -T edugo-tracker tar -cf - -C /data media | gzip > "$OUT/media-$stamp.tar.gz"
    gzip -t "$OUT/media-$stamp.tar.gz"
fi

# The settings file holds the secret key; without it, saved AI keys cannot be read after a restore.
cp .env "$OUT/env-$stamp.bak"
chmod 600 "$OUT/env-$stamp.bak"

# Also lock the folder and anything older (the first copies were made before this line existed).
chmod 700 "$OUT"
chmod 600 "$OUT"/*.sqlite3 "$OUT"/*.tar.gz 2>/dev/null || true

# 3. Forget old automatic backups (files you made by hand have other names and are never touched).
find "$OUT" -maxdepth 1 -type f \( -name 'db-2*.sqlite3' -o -name 'media-2*.tar.gz' -o -name 'env-2*.bak' \) -mtime +"$KEEP_DAYS" -delete

echo "$(date '+%F %T') ok db-$stamp.sqlite3 $(du -h "$OUT/db-$stamp.sqlite3" | cut -f1)"
