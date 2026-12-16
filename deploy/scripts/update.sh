#!/usr/bin/env bash
set -euo pipefail

INSTANCE=""
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --instance) INSTANCE="$2"; shift 2 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

if [[ -z "$INSTANCE" ]]; then
  echo "Usage: update.sh --instance <hub_id>"
  exit 1
fi

INST_DIR="$ROOT/instances/$INSTANCE"
if [[ -f "$INST_DIR/secrets.env" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$INST_DIR/secrets.env"
  set +a
fi

export HUB_ID="$INSTANCE"
COMPOSE_FILE="$ROOT/deploy/docker/docker-compose.yml"
echo "Pulling / rebuilding..."
git -C "$ROOT" pull --ff-only || true
docker compose -f "$COMPOSE_FILE" -p "aihub-$INSTANCE" up -d --build postgres redis api
"$ROOT/deploy/scripts/healthcheck.sh" --instance "$INSTANCE"
echo "Update complete."
