#!/usr/bin/env bash
set -euo pipefail

INSTANCE="${1:-}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --instance) INSTANCE="$2"; shift 2 ;;
    *) shift ;;
  esac
done

API_URL="${API_URL:-http://localhost:8000/health}"
for i in $(seq 1 60); do
  if body="$(curl -fsS "$API_URL")"; then
    echo "API reachable: $API_URL"
    echo "$body"
    # Prefer structured checks when present (Phase 1+).
    PYBIN=""
    if command -v python3 >/dev/null 2>&1; then PYBIN=python3
    elif command -v python >/dev/null 2>&1; then PYBIN=python
    fi
    if [[ -n "$PYBIN" ]]; then
      echo "$body" | "$PYBIN" -c '
import json,sys
data=json.load(sys.stdin)
status=str(data.get("status",""))
checks=data.get("checks") or {}
db=checks.get("db","")
if status not in {"ok", ""}:
    raise SystemExit("health not ok: status=%s checks=%s" % (status, checks))
if status=="degraded" or (db and not str(db).startswith("ok")):
    raise SystemExit("health degraded: status=%s checks=%s" % (status, checks))
print("health ok")
'
    fi
    exit 0
  fi
  sleep 2
done
echo "Healthcheck failed for $API_URL (instance=${INSTANCE:-unknown})"
exit 1
