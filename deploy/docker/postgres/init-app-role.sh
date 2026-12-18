#!/bin/bash
# Runs as postgres docker entrypoint init (first boot only).
# Creates non-superuser aihub_app so RLS is enforceable (superuser bypasses RLS).
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<EOSQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aihub_app') THEN
    CREATE ROLE aihub_app LOGIN PASSWORD '${POSTGRES_PASSWORD}'
      NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE INHERIT;
  ELSE
    ALTER ROLE aihub_app WITH LOGIN PASSWORD '${POSTGRES_PASSWORD}'
      NOSUPERUSER NOBYPASSRLS;
  END IF;
END
\$\$;
GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO aihub_app;
GRANT USAGE, CREATE ON SCHEMA public TO aihub_app;
EOSQL
