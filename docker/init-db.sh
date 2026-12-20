#!/bin/sh
set -eu
: "${POSTGRES_PASSWORD:?}" "${HEMOFLOW_APP_PASSWORD:?}" "${HEMOFLOW_TEST_PASSWORD:?}"
export PGPASSWORD="$POSTGRES_PASSWORD"
# Generated passwords must be URL-safe (letters, digits, underscores and hyphens).
case "$HEMOFLOW_APP_PASSWORD$HEMOFLOW_TEST_PASSWORD" in *[!a-zA-Z0-9_-]*) exit 1 ;; esac
{
  printf "CREATE ROLE hemoflow_app LOGIN PASSWORD '%s';\n" "$HEMOFLOW_APP_PASSWORD"
  printf "CREATE ROLE hemoflow_test_app LOGIN PASSWORD '%s';\n" "$HEMOFLOW_TEST_PASSWORD"
  cat <<'SQL'
CREATE DATABASE hemoflow_test;
REVOKE ALL ON DATABASE hemoflow FROM PUBLIC;
REVOKE ALL ON DATABASE hemoflow_test FROM PUBLIC;
GRANT CONNECT ON DATABASE hemoflow TO hemoflow_app;
GRANT CONNECT ON DATABASE hemoflow_test TO hemoflow_test_app;
SQL
} | psql --username postgres --dbname hemoflow --set ON_ERROR_STOP=1 >/dev/null
for database in hemoflow hemoflow_test; do
  role=hemoflow_app
  [ "$database" != hemoflow_test ] || role=hemoflow_test_app
  psql --username postgres --dbname "$database" --set ON_ERROR_STOP=1 <<SQL
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO $role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT SELECT,INSERT,UPDATE,DELETE ON TABLES TO $role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT USAGE,SELECT ON SEQUENCES TO $role;
SQL
done
