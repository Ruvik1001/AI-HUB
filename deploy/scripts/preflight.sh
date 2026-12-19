#!/usr/bin/env bash
# Local/server preflight. Never prints secret values. --dry-run is the default-safe plan mode.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
INSTANCE=""
DRY_RUN=0
TARGET="local"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --instance) INSTANCE="$2"; shift 2 ;;
    --target) TARGET="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

if [[ -z "$INSTANCE" ]]; then
  echo "Usage: preflight.sh --instance <hub_id> [--target local|server] [--dry-run]"
  exit 1
fi

fail=0
note() { echo "$1"; }
bad() { echo "FAIL: $1"; fail=1; }

note "preflight instance=$INSTANCE target=$TARGET dry_run=$DRY_RUN"
note "hostname=$(hostname 2>/dev/null || echo unknown)"
note "os=$(uname -srm 2>/dev/null || echo unknown)"

if command -v docker >/dev/null 2>&1; then
  note "docker=$(docker version --format '{{.Server.Version}}' 2>/dev/null || echo unavailable)"
else
  bad "docker not installed"
fi
if docker compose version >/dev/null 2>&1; then
  note "compose=$(docker compose version --short 2>/dev/null || echo present)"
else
  bad "docker compose not available"
fi

if command -v python3 >/dev/null 2>&1; then
  note "python3=$(python3 -V 2>&1)"
fi

if command -v df >/dev/null 2>&1; then
  df -h "$ROOT" | awk 'NR==1 || NR==2 {print}'
fi

INST="$ROOT/instances/$INSTANCE"
if [[ -d "$INST" ]]; then
  note "instance_dir=present"
else
  note "instance_dir=missing (copy instances/_template)"
fi

SECRETS="missing"
if [[ -f "$INST/secrets.env" ]]; then
  SECRETS="present"
  # Presence only. Do not print values.
  for key in POSTGRES_PASSWORD JWT_SECRET AIHUB_MCP_GATEWAY_TOKEN; do
    if grep -q "^${key}=" "$INST/secrets.env"; then
      val="$(grep "^${key}=" "$INST/secrets.env" | cut -d= -f2-)"
      if [[ -z "$val" || "$val" == change-me* || "$val" == replace-with* ]]; then
        note "secret_${key}=placeholder_or_empty"
      else
        note "secret_${key}=set"
      fi
    else
      note "secret_${key}=absent"
    fi
  done
fi
note "secrets_env=$SECRETS"

if [[ "$DRY_RUN" == "1" ]]; then
  note "DRY-RUN: no SSH, no server login, no compose up"
fi

if [[ "$fail" -ne 0 ]]; then
  exit 1
fi
note "preflight complete"
