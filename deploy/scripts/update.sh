#!/usr/bin/env bash
set -euo pipefail

INSTANCE=""
DRY_RUN=0
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$ROOT/deploy/docker/docker-compose.prod.yml}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --instance) INSTANCE="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

if [[ -z "$INSTANCE" ]]; then
  echo "Usage: update.sh --instance <hub_id> [--dry-run]"
  exit 1
fi

if [[ "$DRY_RUN" == "1" ]]; then
  echo "DRY-RUN update instance=$INSTANCE"
  echo "Would backup, rebuild, migrate, then wait /readyz."
  echo "No containers or backups are changed."
  exit 0
fi

INST_DIR="$ROOT/instances/$INSTANCE"
if [[ -f "$INST_DIR/secrets.env" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$INST_DIR/secrets.env"
  set +a
fi

export HUB_ID="$INSTANCE"
export HUB_INSTANCE="$INSTANCE"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD required}"

echo "Backing up before update…"
"$ROOT/deploy/scripts/backup.sh" "$INSTANCE" "$ROOT/backups"

echo "Rebuilding / recreating (migrate job runs first)…"
docker compose -f "$COMPOSE_FILE" -p "aihub-$INSTANCE" up -d --build
API_URL="${API_URL:-http://localhost:${API_PORT:-8100}/readyz}" \
  "$ROOT/deploy/scripts/healthcheck.sh" --instance "$INSTANCE"
echo "Update complete."
