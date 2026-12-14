#!/bin/sh
set -e

# Any command given (e.g. "python manage.py test") runs as-is.
if [ "$#" -gt 0 ]; then
  exec "$@"
fi

python manage.py migrate --noinput

if [ "$DJANGO_DEBUG" = "1" ]; then
  exec python manage.py runserver 0.0.0.0:8000
fi

python manage.py collectstatic --noinput
exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers "${GUNICORN_WORKERS:-3}" --access-logfile -
