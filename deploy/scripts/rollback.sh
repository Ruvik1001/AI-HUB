#!/usr/bin/env bash
# Container rollback to previously recorded image tag/digests. No volume deletes.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
INSTANCE=""
DRY_RUN=0
COMPOSE_FILE="${COMPOSE_FILE:-$ROOT/deploy/docker/docker-compose.prod.yml}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --instance) INSTANCE="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

if [[ -z "$INSTANCE" ]]; then
  echo "Usage: rollback.sh --instance <hub_id> [--dry-run]"
  echo "Pin previous AIHUB_IMAGE_* digests in the environment before running."
  exit 1
fi

echo "rollback instance=$INSTANCE"
echo "Does not run docker compose down -v, DROP DATABASE, or alembic downgrade."
echo "Schema rollback is restore.sh with CONFIRM=YES on a disposable/staging target."

if [[ "$DRY_RUN" == "1" ]]; then
  echo "DRY-RUN: would recreate services with currently exported image pins."
  exit 0
fi

if [[ -f "$ROOT/instances/$INSTANCE/secrets.env" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ROOT/instances/$INSTANCE/secrets.env"
  set +a
fi
export HUB_INSTANCE="$INSTANCE"
export HUB_ID="$INSTANCE"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD required}"

docker compose -f "$COMPOSE_FILE" -p "aihub-$INSTANCE" up -d
API_URL="${API_URL:-http://localhost:${API_PORT:-8100}/readyz}" \
  "$ROOT/deploy/scripts/healthcheck.sh" --instance "$INSTANCE"
echo "rollback recreate complete"
