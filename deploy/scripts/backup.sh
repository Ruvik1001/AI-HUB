#!/usr/bin/env bash
set -euo pipefail
# Backup Postgres for a hub instance (compose project). Does not include secrets.env.
INSTANCE="${1:-}"
OUT_DIR="${2:-./backups}"
COMPOSE_FILE="${COMPOSE_FILE:-deploy/docker/docker-compose.prod.yml}"
PROJECT="${COMPOSE_PROJECT:-aihub-${INSTANCE:-team}}"
mkdir -p "$OUT_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
NAME="aihub-${INSTANCE:-default}-${STAMP}.sql.gz"
META="${NAME%.sql.gz}.meta.json"
echo "Dumping postgres to $OUT_DIR/$NAME (project=$PROJECT)"
docker compose -f "$COMPOSE_FILE" -p "$PROJECT" exec -T postgres \
  pg_dump -U aihub --no-owner --no-acl aihub | gzip -9 > "$OUT_DIR/$NAME"
SHA="$(sha256sum "$OUT_DIR/$NAME" | awk '{print $1}')"
cat > "$OUT_DIR/$META" <<EOF
{
  "file": "$NAME",
  "sha256": "$SHA",
  "created_at": "$STAMP",
  "instance": "${INSTANCE:-default}",
  "format": "pg_dump_sql_gz",
  "contains_secrets": false
}
EOF
echo "OK $OUT_DIR/$NAME sha256=$SHA"
echo "Also back up instances/${INSTANCE:-}/secrets.env and hub.yaml offline."
