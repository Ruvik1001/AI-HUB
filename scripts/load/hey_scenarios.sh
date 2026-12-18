#!/usr/bin/env bash
# hey smoke against a running API (small-team load — not a published capacity claim).
# Requires: hey (https://github.com/rakyll/hey), API on BASE_URL.
set -euo pipefail
BASE_URL="${BASE_URL:-http://localhost:8000}"
N="${N:-50}"
C="${C:-5}"

echo "== health =="
hey -n "$N" -c "$C" "$BASE_URL/health"
echo "== livez =="
hey -n "$N" -c "$C" "$BASE_URL/livez"
echo "== startup =="
hey -n "$N" -c "$C" "$BASE_URL/startup"
echo "== metrics =="
hey -n "$N" -c 2 "$BASE_URL/metrics"

if [[ -n "${TOKEN:-}" ]]; then
  echo "== chat (auth) =="
  hey -n 20 -c 2 -m POST -H "Authorization: Bearer $TOKEN" \
    -H "Content-Type: application/json" \
    -d '{"message":"ping","stream":false}' \
    "$BASE_URL/api/v1/chat"
  echo "== task enqueue =="
  hey -n 20 -c 2 -m POST -H "Authorization: Bearer $TOKEN" \
    -H "Content-Type: application/json" \
    -d '{"type":"echo","payload":{"text":"load"}}' \
    "$BASE_URL/api/v1/tasks"
else
  echo "TOKEN unset — chat/tasks scenarios SKIPPED (NOT RUN)"
fi

echo "Done. Record p50/p95/p99 into docs/engineering/PERFORMANCE_BASELINE.md with host + commit."
