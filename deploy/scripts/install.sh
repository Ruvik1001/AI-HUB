#!/usr/bin/env bash
set -euo pipefail

INSTANCE=""
RESTORE=""
PROFILE="${PROFILE:-prod}"  # prod | dev
DRY_RUN=0
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --instance) INSTANCE="$2"; shift 2 ;;
    --restore) RESTORE="$2"; shift 2 ;;
    --profile) PROFILE="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

if [[ -z "$INSTANCE" ]]; then
  echo "Usage: install.sh --instance <hub_id> [--profile prod|dev] [--restore backup.tar.gz] [--dry-run]"
  exit 1
fi

INST_DIR="$ROOT/instances/$INSTANCE"
if [[ ! -d "$INST_DIR" ]]; then
  echo "Missing instance dir: $INST_DIR (copy from instances/_template)"
  exit 1
fi
if [[ -n "$RESTORE" ]]; then
  echo "Restoring instance archive from $RESTORE"
  mkdir -p "$INST_DIR/data"
  tar -xzf "$RESTORE" -C "$INST_DIR"
fi

if [[ -f "$INST_DIR/secrets.env" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$INST_DIR/secrets.env"
  set +a
fi

export HUB_ID="$INSTANCE"
export HUB_INSTANCE="$INSTANCE"

if [[ "$DRY_RUN" == "1" ]]; then
  echo "DRY-RUN install instance=$INSTANCE profile=$PROFILE"
  echo "Would use compose profile=$PROFILE and wait for readiness."
  echo "No containers, volumes, or secrets files are changed."
  exit 0
fi

if [[ -f "$INST_DIR/hub.yaml" ]]; then
  YAML_HUB_ID="$(grep -E '^hub_id:' "$INST_DIR/hub.yaml" | head -1 | awk '{print $2}')"
  if [[ "$YAML_HUB_ID" != "$INSTANCE" ]]; then
    echo "hub.yaml hub_id '$YAML_HUB_ID' must equal instance '$INSTANCE'"
    exit 1
  fi
fi

if [[ "$PROFILE" == "dev" ]]; then
  COMPOSE_FILE="$ROOT/deploy/docker/docker-compose.yml"
  echo "Building and starting DEV hub: $INSTANCE"
  docker compose -f "$COMPOSE_FILE" -p "aihub-$INSTANCE" up -d --build postgres redis api
else
  COMPOSE_FILE="$ROOT/deploy/docker/docker-compose.prod.yml"
  : "${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in secrets.env}"
  echo "Building and starting PROD hub: $INSTANCE (migrate then api+worker)"
  docker compose -f "$COMPOSE_FILE" -p "aihub-$INSTANCE" up -d --build
fi

echo "Waiting for health..."
if [[ "$PROFILE" != "dev" ]]; then
  API_URL="${API_URL:-http://localhost:${API_PORT:-8100}/readyz}"
else
  API_URL="${API_URL:-http://localhost:8000/health}"
fi
API_URL="$API_URL" "$ROOT/deploy/scripts/healthcheck.sh" --instance "$INSTANCE"
echo "Install complete."
echo "Tip: web profile → docker compose -f $COMPOSE_FILE -p aihub-$INSTANCE --profile web up -d"
