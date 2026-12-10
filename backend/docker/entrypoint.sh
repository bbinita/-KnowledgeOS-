#!/bin/sh
# Container entrypoint: wait for the database, apply migrations, collect static
# assets, then hand off to gunicorn or the Celery worker.
set -eu

python - <<'PY'
import os
import sys
import time

import psycopg

url = os.environ.get("DATABASE_URL")
if not url:
    sys.exit(0)

for attempt in range(1, 31):
    try:
        with psycopg.connect(url, connect_timeout=3):
            pass
        break
    except Exception:
        if attempt == 30:
            raise
        time.sleep(2)
PY

if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
  python manage.py migrate --noinput
fi

# Workers do not serve static files; only the web process needs this.
if [ "${RUN_COLLECTSTATIC:-1}" = "1" ] && [ "${1:-}" = "gunicorn" ]; then
  python manage.py collectstatic --noinput
fi

exec "$@"
