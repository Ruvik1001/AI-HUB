#!/usr/bin/env bash
# Restore Postgres from gzipped (optionally Fernet) dump. DESTRUCTIVE.
# Guards: CONFIRM=YES + CONFIRM_TARGET=<compose project> must match COMPOSE_PROJECT.
# Refuses known production project names unless AIHUB_ALLOW_PROD_RESTORE=1.
set -euo pipefail
DUMP="${1:?usage: restore.sh dump.sql.gz[.enc]}"
COMPOSE_FILE="${COMPOSE_FILE:-deploy/docker/docker-compose.prod.yml}"
PROJECT="${COMPOSE_PROJECT:-aihub-${HUB_INSTANCE:-team}}"

if [[ "${CONFIRM:-}" != "YES" ]]; then
  echo "Refusing restore without CONFIRM=YES" >&2
  exit 2
fi
if [[ "${CONFIRM_TARGET:-}" != "$PROJECT" ]]; then
  echo "Refusing restore: set CONFIRM_TARGET=$PROJECT (got '${CONFIRM_TARGET:-}')" >&2
  exit 2
fi

# Production endpoint protection
PROD_PATTERNS="${AIHUB_PROD_PROJECT_GLOBS:-aihub-prod aihub-production aihub-live}"
ALLOW_PROD="${AIHUB_ALLOW_PROD_RESTORE:-0}"
for pat in $PROD_PATTERNS; do
  if [[ "$PROJECT" == "$pat" || "$PROJECT" == *prod* || "$PROJECT" == *production* ]]; then
    if [[ "$ALLOW_PROD" != "1" && "$ALLOW_PROD" != "true" ]]; then
      echo "Refusing restore into production-like project='$PROJECT' without AIHUB_ALLOW_PROD_RESTORE=1" >&2
      exit 3
    fi
  fi
done

if [[ ! -f "$DUMP" ]]; then
  echo "Dump not found: $DUMP" >&2
  exit 1
fi

WORKDIR="${TMPDIR:-/tmp}/aihub-restore-$$"
mkdir -p "$WORKDIR"
cleanup() { rm -rf "$WORKDIR"; }
trap cleanup EXIT

SQL_GZ="$DUMP"
if [[ "$DUMP" == *.enc ]]; then
  if [[ -z "${AIHUB_BACKUP_KEY:-}${AIHUB_BACKUP_PASSPHRASE:-}" ]]; then
    echo "Encrypted dump requires AIHUB_BACKUP_KEY or AIHUB_BACKUP_PASSPHRASE" >&2
    exit 1
  fi
  SQL_GZ="$WORKDIR/plain.sql.gz"
  EXPECT_PLAIN=""
  META_CANDIDATE="${DUMP%.sql.gz.enc}.meta.json"
  if [[ -f "$META_CANDIDATE" ]]; then
    EXPECT_PLAIN="$(python3 -c "import json;d=json.load(open('$META_CANDIDATE'));print(d.get('sha256_plain') or '')" 2>/dev/null || true)"
  fi
  EXPECT_PLAIN="$EXPECT_PLAIN" DUMP="$DUMP" SQL_GZ="$SQL_GZ" uv run python -c "
import os
from pathlib import Path
from ai_hub_core.backup_crypto import decrypt_file
exp = os.environ.get('EXPECT_PLAIN') or None
decrypt_file(Path(os.environ['DUMP']), Path(os.environ['SQL_GZ']), expect_plain_sha256=exp)
"
fi

# Checksum verify against manifest when present
BASE_META=""
case "$DUMP" in
  *.sql.gz.enc) BASE_META="${DUMP%.sql.gz.enc}.meta.json" ;;
  *.sql.gz) BASE_META="${DUMP%.sql.gz}.meta.json" ;;
esac
if [[ -n "$BASE_META" && -f "$BASE_META" ]]; then
  echo "Meta: $BASE_META"
  EXPECT="$(python3 -c "import json;print(json.load(open('$BASE_META')).get('sha256') or '')" 2>/dev/null || true)"
  if [[ -n "${EXPECT:-}" ]]; then
    ACTUAL="$(sha256sum "$DUMP" | awk '{print $1}')"
    if [[ "$EXPECT" != "$ACTUAL" ]]; then
      echo "Checksum mismatch: expected $EXPECT got $ACTUAL" >&2
      exit 1
    fi
    echo "Checksum OK"
  fi
fi

echo "Restoring into project=$PROJECT (destructive)"
gunzip -c "$SQL_GZ" | docker compose -f "$COMPOSE_FILE" -p "$PROJECT" exec -T postgres \
  psql -U aihub -d aihub -v ON_ERROR_STOP=1
echo "Restore complete from $DUMP into $PROJECT"
