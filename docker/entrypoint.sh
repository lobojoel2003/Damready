#!/bin/sh
# Optionally migrate the database before starting. Safe to run on every start.
set -e
if [ "${DAMREADY_MIGRATE:-1}" = "1" ]; then
  python manage.py migrate --noinput
fi
exec "$@"
