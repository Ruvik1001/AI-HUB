#!/usr/bin/env bash
set -euo pipefail

INSTANCE=""
RESTORE=""
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --instance) INSTANCE="$2"; shift 2 ;;
    --restore) RESTORE="$2"; shift 2 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

if [[ -z "$INSTANCE" ]]; then
  echo "Usage: install.sh --instance <hub_id> [--restore backup.tar.gz]"
  exit 1
fi

INST_DIR="$ROOT/instances/$INSTANCE"
if [[ ! -d "$INST_DIR" ]]; then
  echo "Missing instance dir: $INST_DIR (copy from instances/_template)"
  exit 1
fi

if [[ -n "$RESTORE" ]]; then
  echo "Restoring from $RESTORE"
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
COMPOSE_FILE="$ROOT/deploy/docker/docker-compose.yml"
echo "Building and starting hub instance: $INSTANCE"
docker compose -f "$COMPOSE_FILE" -p "aihub-$INSTANCE" up -d --build postgres redis api

echo "Waiting for health..."
"$ROOT/deploy/scripts/healthcheck.sh" --instance "$INSTANCE"
echo "Install complete. API: http://localhost:8000/health"
echo "Tip: run Secrets wizard in Web UI or fill secrets.env"
