#!/usr/bin/env bash
# Idempotent deploy plan. Does not start services or print secrets.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
INSTANCE=""
PROFILE="${PROFILE:-prod}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --instance) INSTANCE="$2"; shift 2 ;;
    --profile) PROFILE="$2"; shift 2 ;;
    --dry-run) shift ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

if [[ -z "$INSTANCE" ]]; then
  echo "Usage: plan.sh --instance <hub_id> [--profile prod|dev] [--dry-run]"
  exit 1
fi

if [[ "$PROFILE" == "dev" ]]; then
  COMPOSE_FILE="$ROOT/deploy/docker/docker-compose.yml"
else
  COMPOSE_FILE="$ROOT/deploy/docker/docker-compose.prod.yml"
fi

echo "plan instance=$INSTANCE profile=$PROFILE"
echo "compose_file=$COMPOSE_FILE"
echo "project=aihub-$INSTANCE"
echo "bundle_schema=$(cat "$ROOT/deploy/BUNDLE_SCHEMA")"
echo "product_version=$(cat "$ROOT/VERSION")"
echo "images must be pinned by immutable tag or digest; :latest is not a deploy identifier"
echo "readiness gate: GET /readyz (production requires DB + Redis + worker heartbeat)"
echo "liveness gate: GET /livez"
echo "migrate: one-shot compose service; AIHUB_AUTO_MIGRATE=0 on API"
echo "backup before update: deploy/scripts/backup.sh"
echo "rollback: deploy/scripts/rollback.sh --instance $INSTANCE"
echo "secrets: instances/$INSTANCE/secrets.env (values never printed)"

export HUB_INSTANCE="$INSTANCE"
export HUB_ID="$INSTANCE"
export POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-plan-placeholder}"
if [[ ! -f "$ROOT/instances/$INSTANCE/secrets.env" ]]; then
  echo "secrets.env absent — compose config check skipped until instance secrets exist"
  echo "plan complete (no containers started)"
  exit 0
fi
docker compose -f "$COMPOSE_FILE" -p "aihub-$INSTANCE" config --quiet
echo "compose config: ok"
echo "plan complete (no containers started)"
