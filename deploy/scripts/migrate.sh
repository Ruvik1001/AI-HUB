#!/usr/bin/env bash
# Controlled one-shot schema upgrade (do not run from multiple API replicas).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$ROOT/deploy/docker/docker-compose.prod.yml}"
INSTANCE="${HUB_INSTANCE:-team}"

export HUB_INSTANCE="$INSTANCE"
if [[ -f "$ROOT/instances/$INSTANCE/secrets.env" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ROOT/instances/$INSTANCE/secrets.env"
  set +a
fi
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD required}"

echo "Running migrate job (compose project)…"
docker compose -f "$COMPOSE_FILE" -p "aihub-$INSTANCE" run --rm migrate
echo "migrate complete"
