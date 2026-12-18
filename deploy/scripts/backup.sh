#!/usr/bin/env bash
set -euo pipefail
# Backup Postgres for a hub instance (compose project). Does not include secrets.env.
# Optional encryption: set AIHUB_BACKUP_KEY (Fernet) or AIHUB_BACKUP_PASSPHRASE.
INSTANCE="${1:-}"
OUT_DIR="${2:-./backups}"
COMPOSE_FILE="${COMPOSE_FILE:-deploy/docker/docker-compose.prod.yml}"
PROJECT="${COMPOSE_PROJECT:-aihub-${INSTANCE:-team}}"
RETENTION_DAYS="${AIHUB_BACKUP_RETENTION_DAYS:-14}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
mkdir -p "$OUT_DIR"
# Protect backup dir from casual wipe (best-effort)
chmod 700 "$OUT_DIR" 2>/dev/null || true
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
NAME="aihub-${INSTANCE:-default}-${STAMP}.sql.gz"
META="${NAME%.sql.gz}.meta.json"
echo "Dumping postgres to $OUT_DIR/$NAME (project=$PROJECT)"
docker compose -f "$COMPOSE_FILE" -p "$PROJECT" exec -T postgres \
  pg_dump -U aihub --no-owner --no-acl aihub | gzip -9 > "$OUT_DIR/$NAME"
SHA="$(sha256sum "$OUT_DIR/$NAME" | awk '{print $1}')"
ENCRYPTED=false
FINAL_NAME="$NAME"
if [[ -n "${AIHUB_BACKUP_KEY:-}${AIHUB_BACKUP_PASSPHRASE:-}" ]]; then
  python3 - <<PY
from pathlib import Path
from ai_hub_core.backup_crypto import encrypt_file
src = Path("$OUT_DIR/$NAME")
dest = Path("$OUT_DIR/${NAME}.enc")
meta = encrypt_file(src, dest)
print(meta["sha256_cipher"])
src.unlink()
PY
  FINAL_NAME="${NAME}.enc"
  ENCRYPTED=true
  SHA="$(sha256sum "$OUT_DIR/$FINAL_NAME" | awk '{print $1}')"
fi
cat > "$OUT_DIR/$META" <<EOF
{
  "file": "$FINAL_NAME",
  "sha256": "$SHA",
  "created_at": "$STAMP",
  "instance": "${INSTANCE:-default}",
  "format": "pg_dump_sql_gz$([ "$ENCRYPTED" = true ] && echo _fernet || true)",
  "encrypted": $ENCRYPTED,
  "contains_secrets": false,
  "retention_days": $RETENTION_DAYS,
  "app_version_hint": "$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)"
}
EOF
# Retention: delete dumps older than RETENTION_DAYS (keeps .meta.json until dump gone)
find "$OUT_DIR" -maxdepth 1 -type f \\( -name 'aihub-*.sql.gz' -o -name 'aihub-*.sql.gz.enc' \\) -mtime +"$RETENTION_DAYS" -delete || true
echo "OK $OUT_DIR/$FINAL_NAME sha256=$SHA encrypted=$ENCRYPTED"
echo "Also back up instances/${INSTANCE:-}/secrets.env, hub.yaml, and AIHUB_BACKUP_KEY offline (WORM/offline copy recommended)."
