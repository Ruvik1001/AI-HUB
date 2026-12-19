#!/usr/bin/env bash
# Sanitized diagnostic bundle. Never copies secrets.env, tokens, or user payloads.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
INSTANCE=""
OUT=""
DRY_RUN=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --instance) INSTANCE="$2"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

if [[ -z "$INSTANCE" ]]; then
  echo "Usage: diagnostic_bundle.sh --instance <hub_id> [--out dir] [--dry-run]"
  exit 1
fi

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="${OUT:-$ROOT/diagnostic-bundles/aihub-${INSTANCE}-${STAMP}}"
echo "diagnostic bundle instance=$INSTANCE out=$OUT"

if [[ "$DRY_RUN" == "1" ]]; then
  echo "DRY-RUN: would collect versions, compose ps, /livez /readyz, and redacted logs."
  exit 0
fi

mkdir -p "$OUT"
chmod 700 "$OUT" 2>/dev/null || true

{
  echo "created_utc=$STAMP"
  echo "instance=$INSTANCE"
  echo "git_sha=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)"
  echo "product_version=$(cat "$ROOT/VERSION")"
  echo "bundle_schema=$(cat "$ROOT/deploy/BUNDLE_SCHEMA")"
} > "$OUT/manifest.txt"

redact() {
  sed -E \
    -e 's/(Authorization:[[:space:]]*Bearer[[:space:]]+)[^[:space:]]+/\1REDACTED/Ig' \
    -e 's/(password|passwd|secret|token|api[_-]?key)[=:][^[:space:]]+/\1=REDACTED/Ig' \
    -e 's/-----BEGIN [A-Z ]+-----.*-----END [A-Z ]+-----/REDACTED_PEM/g'
}

API_PORT="${API_PORT:-8100}"
{
  echo "== livez =="
  curl -fsS "http://127.0.0.1:${API_PORT}/livez" || echo "livez_unreachable"
  echo
  echo "== readyz =="
  curl -sS "http://127.0.0.1:${API_PORT}/readyz" || echo "readyz_unreachable"
  echo
} | redact > "$OUT/health.txt"

if command -v docker >/dev/null 2>&1; then
  docker compose -f "$ROOT/deploy/docker/docker-compose.prod.yml" -p "aihub-$INSTANCE" ps \
    > "$OUT/compose-ps.txt" 2>&1 || true
  docker compose -f "$ROOT/deploy/docker/docker-compose.prod.yml" -p "aihub-$INSTANCE" logs --tail 200 \
    2>&1 | redact > "$OUT/compose-logs.txt" || true
fi

# Explicitly refuse secret files.
if find "$OUT" -iname '*secret*' -o -iname '*.pem' -o -iname '.env' | grep -q .; then
  echo "FAIL: diagnostic bundle contains a secret-like filename" >&2
  exit 1
fi

echo "wrote $OUT"
