#!/bin/sh
set -eu
: "${POSTGRES_PASSWORD:?}" "${POSTGRES_DB:?}"
export PGPASSWORD="$POSTGRES_PASSWORD" PGCONNECT_TIMEOUT=3
# The initializer's provisional server listens only on a Unix socket.
# TCP + password + SQL prevents that provisional server from being declared ready.
psql --host=127.0.0.1 --port=5432 --username="${POSTGRES_USER:-postgres}" \
  --dbname="$POSTGRES_DB" --no-password -Atqc 'SELECT 1' >/dev/null
