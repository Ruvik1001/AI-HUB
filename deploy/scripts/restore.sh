#!/usr/bin/env bash
set -euo pipefail
# Restore Postgres from gzipped dump. DESTRUCTIVE — requires CONFIRM=YES.
DUMP="${1:?usage: restore.sh dump.sql.gz}"
COMPOSE_FILE="${COMPOSE_FILE:-deploy/docker/docker-compose.prod.yml}"
PROJECT="${COMPOSE_PROJECT:-aihub-${HUB_INSTANCE:-team}}"
if [[ "${CONFIRM:-}" != "YES" ]]; then
  echo "Refusing restore without CONFIRM=YES"
  exit 2
fi
if [[ ! -f "$DUMP" ]]; then
  echo "Dump not found: $DUMP"
  exit 1
fi
META="${DUMP%.sql.gz}.meta.json"
if [[ -f "$META" ]]; then
  echo "Meta: $META"
  EXPECT="$(python3 -c "import json;print(json.load(open('$META'))['sha256'])" 2>/dev/null || true)"
  if [[ -n "${EXPECT:-}" ]]; then
    ACTUAL="$(sha256sum "$DUMP" | awk '{print $1}')"
    if [[ "$EXPECT" != "$ACTUAL" ]]; then
      echo "Checksum mismatch: expected $EXPECT got $ACTUAL"
      exit 1
    fi
    echo "Checksum OK"
  fi
fi
echo "Restoring into project=$PROJECT (destructive)"
gunzip -c "$DUMP" | docker compose -f "$COMPOSE_FILE" -p "$PROJECT" exec -T postgres \
  psql -U aihub -d aihub -v ON_ERROR_STOP=1
echo "Restore complete from $DUMP"
