#!/bin/sh
# Apply database migrations before starting, unless told not to.
set -e
if [ "${JUDGEROOM_MIGRATE:-1}" = "1" ]; then
  python manage.py migrate --noinput
fi
if [ "${JUDGEROOM_SEED_DEMO:-0}" = "1" ]; then
  python manage.py seed_demo
fi
exec "$@"
