#!/usr/bin/env bash
# Restore drill into an isolated compose project (does not touch production data).
# Usage: ./deploy/scripts/restore_drill.sh [path-to-dump.sql.gz]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DRILL_PROJECT="${DRILL_PROJECT:-aihub-restore-drill}"
COMPOSE_FILE="$ROOT/deploy/docker/docker-compose.yml"
DUMP="${1:-}"
WORKDIR="${TMPDIR:-/tmp}/aihub-restore-drill-$$"
mkdir -p "$WORKDIR"

cleanup() {
  docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$WORKDIR"
}
trap cleanup EXIT

echo "== restore drill: start isolated postgres =="
docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" up -d postgres
for i in $(seq 1 30); do
  if docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" exec -T postgres pg_isready -U aihub -d aihub; then
    break
  fi
  sleep 1
done

if [[ -z "$DUMP" ]]; then
  echo "== no dump provided: creating synthetic dump from empty DB =="
  docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" exec -T postgres \
    pg_dump -U aihub --no-owner aihub | gzip > "$WORKDIR/seed.sql.gz"
  DUMP="$WORKDIR/seed.sql.gz"
fi

echo "== restore dump into drill DB =="
CONFIRM=YES COMPOSE_FILE="$COMPOSE_FILE" COMPOSE_PROJECT="$DRILL_PROJECT" \
  "$ROOT/deploy/scripts/restore.sh" "$DUMP"

echo "== verify connectivity =="
docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" exec -T postgres \
  psql -U aihub -d aihub -c "SELECT 1 AS restore_drill_ok;"

echo "RESTORE_DRILL_OK"
