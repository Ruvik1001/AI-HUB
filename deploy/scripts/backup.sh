#!/usr/bin/env bash
set -euo pipefail
# Backup Postgres volume data for a hub instance (compose project).
INSTANCE="${1:-}"
OUT_DIR="${2:-./backups}"
COMPOSE_FILE="${COMPOSE_FILE:-deploy/docker/docker-compose.yml}"
mkdir -p "$OUT_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
NAME="aihub-${INSTANCE:-default}-${STAMP}.sql.gz"
echo "Dumping postgres to $OUT_DIR/$NAME"
docker compose -f "$COMPOSE_FILE" exec -T postgres pg_dump -U aihub aihub | gzip > "$OUT_DIR/$NAME"
echo "OK $OUT_DIR/$NAME"
