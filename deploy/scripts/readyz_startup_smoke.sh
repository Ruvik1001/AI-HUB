#!/usr/bin/env bash
# Disposable production-profile startup smoke.
# Proves worker can start while API /readyz still requires the worker heartbeat.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN=python
fi
PROJECT="${READYZ_SMOKE_PROJECT:-aihub-readyz-smoke}"
INSTANCE="readyz-smoke"
COMPOSE_FILE="$ROOT/deploy/docker/docker-compose.prod.yml"
API_PORT="${API_PORT:-18100}"

case "$PROJECT" in
  *prod*|*production*|*live*)
    echo "Refusing smoke project name '$PROJECT'" >&2
    exit 3
    ;;
esac

WORKDIR="$(mktemp -d)"
cleanup() {
  docker compose -f "$COMPOSE_FILE" -p "$PROJECT" down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$WORKDIR"
  rm -rf "$ROOT/instances/$INSTANCE"
}
trap cleanup EXIT

mkdir -p "$ROOT/instances/$INSTANCE"
cp "$ROOT/instances/_template/hub.yaml" "$ROOT/instances/$INSTANCE/hub.yaml"
"$PYTHON_BIN" - "$ROOT/instances/$INSTANCE/hub.yaml" "$INSTANCE" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
hub_id = sys.argv[2]
lines = []
replaced = False
for line in path.read_text(encoding="utf-8").splitlines():
    if line.startswith("hub_id:"):
        lines.append(f"hub_id: {hub_id}")
        replaced = True
    else:
        lines.append(line)
if not replaced:
    lines.insert(0, f"hub_id: {hub_id}")
path.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
"$PYTHON_BIN" "$ROOT/deploy/scripts/generate_secrets.py" --instance "$INSTANCE" --root "$ROOT"

export HUB_INSTANCE="$INSTANCE"
export HUB_ID="$INSTANCE"
export API_PORT
POSTGRES_PASSWORD="$(grep '^POSTGRES_PASSWORD=' "$ROOT/instances/$INSTANCE/secrets.env" | cut -d= -f2-)"
export POSTGRES_PASSWORD
export CORS_ORIGINS="http://127.0.0.1"

echo "== starting disposable prod compose project=$PROJECT port=$API_PORT =="
docker compose -f "$COMPOSE_FILE" -p "$PROJECT" up -d --build

echo "== waiting for worker container =="
for i in $(seq 1 90); do
  if docker compose -f "$COMPOSE_FILE" -p "$PROJECT" ps --status running --services | grep -qx worker; then
    echo "worker running"
    break
  fi
  sleep 2
done
docker compose -f "$COMPOSE_FILE" -p "$PROJECT" ps --status running --services | grep -qx worker

echo "== waiting for /readyz (must stay fail-closed until worker heartbeat) =="
ok=0
last_body=""
for i in $(seq 1 90); do
  # curl -f fails while /readyz is 503. Do not treat that empty body as JSON.
  body="$(curl -fsS "http://127.0.0.1:${API_PORT}/readyz" 2>/dev/null || true)"
  if [[ -n "$body" ]]; then
    last_body="$body"
    echo "$body"
    if echo "$body" | "$PYTHON_BIN" -c 'import json,sys; d=json.load(sys.stdin); assert d.get("status")=="ok"; assert d["checks"]["worker_heartbeat"]=="ok"'; then
      ok=1
      break
    fi
  fi
  sleep 2
done
if [[ "$ok" != "1" ]]; then
  echo "FAIL: /readyz did not become ok" >&2
  if [[ -n "$last_body" ]]; then
    echo "$last_body" >&2
  fi
  docker compose -f "$COMPOSE_FILE" -p "$PROJECT" ps >&2 || true
  docker compose -f "$COMPOSE_FILE" -p "$PROJECT" logs --tail 80 api worker >&2 || true
  exit 1
fi

curl -fsS "http://127.0.0.1:${API_PORT}/livez" >/dev/null
echo "readyz startup smoke PASS"
