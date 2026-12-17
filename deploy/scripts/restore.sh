#!/usr/bin/env bash
set -euo pipefail
# Restore Postgres from gzipped dump. DESTRUCTIVE — requires CONFIRM=YES.
DUMP="${1:?usage: restore.sh dump.sql.gz}"
COMPOSE_FILE="${COMPOSE_FILE:-deploy/docker/docker-compose.yml}"
if [[ "${CONFIRM:-}" != "YES" ]]; then
  echo "Refusing restore without CONFIRM=YES"
  exit 2
fi
gunzip -c "$DUMP" | docker compose -f "$COMPOSE_FILE" exec -T postgres psql -U aihub -d aihub
echo "Restore complete from $DUMP"
