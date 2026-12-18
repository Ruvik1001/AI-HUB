#!/usr/bin/env bash
# Ensure aihub_app exists with password and can use the schema (RLS-enforced role).
# Usage: POSTGRES_PASSWORD=… [DATABASE_URL_ADMIN=postgresql://aihub:…@host/aihub] ./deploy/scripts/ensure_app_db_role.sh
set -euo pipefail
PW="${POSTGRES_PASSWORD:?POSTGRES_PASSWORD required}"
ADMIN_URL="${DATABASE_URL_ADMIN:-postgresql://aihub:${PW}@localhost:5432/aihub}"
ADMIN_URL="${ADMIN_URL/postgresql+asyncpg:/postgresql:}"
ADMIN_URL="${ADMIN_URL/postgresql+psycopg:/postgresql:}"

# Escape single quotes in password for SQL literal
PW_SQL="${PW//\'/\'\'}"

psql "$ADMIN_URL" -v ON_ERROR_STOP=1 <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aihub_app') THEN
    EXECUTE format('CREATE ROLE aihub_app LOGIN PASSWORD %L NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE INHERIT', '${PW_SQL}');
  ELSE
    EXECUTE format('ALTER ROLE aihub_app WITH LOGIN PASSWORD %L NOSUPERUSER NOBYPASSRLS', '${PW_SQL}');
  END IF;
END
\$\$;
DO \$\$
DECLARE db text := current_database();
BEGIN
  EXECUTE format('GRANT CONNECT ON DATABASE %I TO aihub_app', db);
END
\$\$;
GRANT USAGE ON SCHEMA public TO aihub_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO aihub_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO aihub_app;
SQL
echo "ensure_app_db_role OK"
