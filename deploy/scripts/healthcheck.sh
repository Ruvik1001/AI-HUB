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
for i in $(seq 1 30); do
  if curl -fsS "$API_URL" >/dev/null; then
    echo "API healthy: $API_URL"
    curl -fsS "$API_URL"
    echo
    exit 0
  fi
  sleep 2
done
echo "Healthcheck failed for $API_URL (instance=${INSTANCE:-unknown})"
exit 1
