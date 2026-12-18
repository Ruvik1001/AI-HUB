#!/usr/bin/env bash
# Hub backup: Postgres dump (+ optional Fernet) + JSON manifest. Never stores the key.
# Failures exit non-zero — do not treat partial output as success.
set -euo pipefail
INSTANCE="${1:-}"
OUT_DIR="${2:-./backups}"
COMPOSE_FILE="${COMPOSE_FILE:-deploy/docker/docker-compose.prod.yml}"
PROJECT="${COMPOSE_PROJECT:-aihub-${INSTANCE:-team}}"
HUB_ID="${HUB_ID:-${INSTANCE:-default}}"
RETENTION_DAYS="${AIHUB_BACKUP_RETENTION_DAYS:-14}"
PROTECT_LAST="${AIHUB_BACKUP_PROTECT_LAST:-1}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

mkdir -p "$OUT_DIR"
chmod 700 "$OUT_DIR" 2>/dev/null || true

uv run python -c "from pathlib import Path; from ai_hub_core.backup_crypto import assert_key_not_in_backup_dir; assert_key_not_in_backup_dir(Path(r'$OUT_DIR'))"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
NAME="aihub-${INSTANCE:-default}-${STAMP}.sql.gz"
META_NAME="aihub-${INSTANCE:-default}-${STAMP}.meta.json"
START_EPOCH="$(date +%s)"

echo "Dumping postgres to $OUT_DIR/$NAME (project=$PROJECT hub_id=$HUB_ID)"
if ! docker compose -f "$COMPOSE_FILE" -p "$PROJECT" exec -T postgres \
  pg_dump -U aihub --no-owner --no-acl aihub | gzip -9 > "$OUT_DIR/$NAME"; then
  echo "FAIL: pg_dump failed" >&2
  rm -f "$OUT_DIR/$NAME"
  exit 1
fi
if [[ ! -s "$OUT_DIR/$NAME" ]]; then
  echo "FAIL: empty dump" >&2
  rm -f "$OUT_DIR/$NAME"
  exit 1
fi

OBJ_STATUS="not_captured"
OBJ_FILE=""
OBJ_SHA=""
HUB_FILES_SRC="${AIHUB_HUB_FILES_DIR:-}"
if [[ -n "$HUB_FILES_SRC" && -d "$HUB_FILES_SRC" ]]; then
  OBJ_FILE="aihub-${INSTANCE:-default}-${STAMP}.hub-files.tgz"
  if ! tar -czf "$OUT_DIR/$OBJ_FILE" -C "$HUB_FILES_SRC" .; then
    echo "FAIL: hub-files tar failed" >&2
    exit 1
  fi
  OBJ_SHA="$(sha256sum "$OUT_DIR/$OBJ_FILE" | awk '{print $1}')"
  OBJ_STATUS="captured"
fi

ENCRYPTED=0
FINAL_NAME="$NAME"
PLAIN_SHA="$(sha256sum "$OUT_DIR/$NAME" | awk '{print $1}')"
SHA="$PLAIN_SHA"
KEY_FP=""

if [[ -n "${AIHUB_BACKUP_KEY:-}${AIHUB_BACKUP_PASSPHRASE:-}" ]]; then
  read -r SHA KEY_FP PLAIN_SHA < <(uv run python -c "
from pathlib import Path
from ai_hub_core.backup_crypto import encrypt_file
src = Path('$OUT_DIR/$NAME')
dest = Path('$OUT_DIR/${NAME}.enc')
meta = encrypt_file(src, dest)
src.unlink()
print(meta['sha256_cipher'], meta.get('key_fingerprint') or '-', meta['sha256_plain'])
")
  FINAL_NAME="${NAME}.enc"
  ENCRYPTED=1
  [[ "$KEY_FP" == "-" ]] && KEY_FP=""
fi

APP_VER="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)"
ALEMBIC="$(docker compose -f "$COMPOSE_FILE" -p "$PROJECT" exec -T postgres \
  psql -U aihub -d aihub -Atc "SELECT version_num FROM alembic_version LIMIT 1" 2>/dev/null || echo unknown)"

export AIHUB_BK_OUT="$OUT_DIR" AIHUB_BK_META="$META_NAME" AIHUB_BK_FILE="$FINAL_NAME"
export AIHUB_BK_SHA="$SHA" AIHUB_BK_PLAIN="$PLAIN_SHA" AIHUB_BK_HUB="$HUB_ID"
export AIHUB_BK_INSTANCE="${INSTANCE:-default}" AIHUB_BK_ENC="$ENCRYPTED"
export AIHUB_BK_RET="$RETENTION_DAYS" AIHUB_BK_PROTECT="$PROTECT_LAST"
export AIHUB_BK_APP="$APP_VER" AIHUB_BK_ALEMBIC="$ALEMBIC" AIHUB_BK_KEYFP="$KEY_FP"
export AIHUB_BK_OBJ_STATUS="$OBJ_STATUS" AIHUB_BK_OBJ_FILE="$OBJ_FILE" AIHUB_BK_OBJ_SHA="$OBJ_SHA"
export AIHUB_BK_PROJECT="$PROJECT" AIHUB_BK_START="$START_EPOCH"

uv run python <<'PY'
import json, os, time
from pathlib import Path
from ai_hub_core.backup_crypto import build_backup_manifest, prune_backups

out = Path(os.environ["AIHUB_BK_OUT"])
obj = {"status": os.environ["AIHUB_BK_OBJ_STATUS"]}
if os.environ.get("AIHUB_BK_OBJ_FILE"):
    obj.update({
        "file": os.environ["AIHUB_BK_OBJ_FILE"],
        "sha256": os.environ.get("AIHUB_BK_OBJ_SHA") or None,
        "note": "may include writes after dump start",
    })
enc = os.environ["AIHUB_BK_ENC"] == "1"
manifest = build_backup_manifest(
    file_name=os.environ["AIHUB_BK_FILE"],
    sha256=os.environ["AIHUB_BK_SHA"],
    hub_id=os.environ["AIHUB_BK_HUB"],
    instance=os.environ["AIHUB_BK_INSTANCE"],
    encrypted=enc,
    retention_days=int(os.environ["AIHUB_BK_RET"]),
    app_version=os.environ["AIHUB_BK_APP"],
    alembic_head=os.environ.get("AIHUB_BK_ALEMBIC") or None,
    object_manifest=obj,
    extra={
        "sha256_plain": os.environ["AIHUB_BK_PLAIN"],
        "key_fingerprint": os.environ.get("AIHUB_BK_KEYFP") or None,
        "compose_project": os.environ["AIHUB_BK_PROJECT"],
        "duration_sec": int(time.time()) - int(os.environ["AIHUB_BK_START"]),
    },
)
(out / os.environ["AIHUB_BK_META"]).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
pr = prune_backups(
    out,
    retention_days=int(os.environ["AIHUB_BK_RET"]),
    protect_last_valid=int(os.environ["AIHUB_BK_PROTECT"]),
)
print(json.dumps({"prune_deleted": pr.deleted, "prune_protected": pr.protected_last}))
if not pr.ok:
    raise SystemExit(pr.error or "prune_failed")
PY

END_EPOCH="$(date +%s)"
echo "OK file=$OUT_DIR/$FINAL_NAME sha256=$SHA encrypted=$ENCRYPTED duration_sec=$((END_EPOCH-START_EPOCH))"
echo "WARN: Keep AIHUB_BACKUP_KEY / secrets.env / hub.yaml in offline escrow — never in $OUT_DIR"
echo "WARN: Backup is NOT production-ready until restore_drill PASSes on disposable env"
