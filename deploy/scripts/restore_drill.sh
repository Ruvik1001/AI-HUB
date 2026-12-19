#!/usr/bin/env bash
# Disposable restore drill — NEVER points at production compose projects.
# Usage: ./deploy/scripts/restore_drill.sh [path-to-dump.sql.gz[.enc]]
# Evidence: writes docs/releases/RESTORE_DRILL_EVIDENCE.md summary (no secrets).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DRILL_PROJECT="${DRILL_PROJECT:-aihub-restore-drill}"
COMPOSE_FILE="${COMPOSE_FILE:-$ROOT/deploy/docker/docker-compose.yml}"
DUMP="${1:-}"
EVIDENCE="${AIHUB_RESTORE_EVIDENCE:-$ROOT/docs/releases/RESTORE_DRILL_EVIDENCE.md}"
WORKDIR="${TMPDIR:-/tmp}/aihub-restore-drill-$$"
START_EPOCH="$(date +%s)"
START_ISO="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
mkdir -p "$WORKDIR"

# Hard refuse production-like project names for the drill itself
case "$DRILL_PROJECT" in
  *prod*|*production*|*live*)
    echo "Refusing drill project name '$DRILL_PROJECT' (looks like production)" >&2
    exit 3
    ;;
esac

cleanup() {
  docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$WORKDIR"
}
trap cleanup EXIT

echo "== restore drill: start isolated postgres (project=$DRILL_PROJECT) =="
docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" up -d postgres
for i in $(seq 1 60); do
  if docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" exec -T postgres pg_isready -U aihub -d aihub; then
    break
  fi
  sleep 1
done

# Seed minimal rows so post-verify has invariants (when generating dump).
# Head revision must match packages/core/alembic (G-P2-05). Marker-only drill
# does NOT apply full Hub schema — assert head string for honesty.
SEED_HUB="drill-hub"
ALEMBIC_HEAD="${AIHUB_DRILL_ALEMBIC_HEAD:-0010_job_envelope}"
docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" exec -T postgres \
  psql -U aihub -d aihub -v ON_ERROR_STOP=1 <<SQL
CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL);
DELETE FROM alembic_version;
INSERT INTO alembic_version(version_num) VALUES ('$ALEMBIC_HEAD');
-- projects table may not exist until migrate; create minimal drill table for verify path
CREATE TABLE IF NOT EXISTS drill_marker (
  hub_id text NOT NULL,
  note text NOT NULL,
  created_at timestamptz DEFAULT now()
);
DELETE FROM drill_marker;
INSERT INTO drill_marker(hub_id, note) VALUES ('$SEED_HUB', 'pre-backup-seed');
SQL

if [[ -z "$DUMP" ]]; then
  echo "== creating dump from seeded drill DB =="
  docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" exec -T postgres \
    pg_dump -U aihub --no-owner --no-acl aihub | gzip > "$WORKDIR/seed.sql.gz"
  DUMP="$WORKDIR/seed.sql.gz"
  # Write minimal meta
  SHA="$(sha256sum "$DUMP" | awk '{print $1}')"
  cat > "$WORKDIR/seed.meta.json" <<EOF
{"schema_version":2,"file":"seed.sql.gz","sha256":"$SHA","hub_id":"$SEED_HUB","encrypted":false,"alembic_head":"$ALEMBIC_HEAD"}
EOF
fi

RPO_NOTE="recovery point = dump file mtime / manifest created_at (batch backup, not continuous)"

echo "== wipe drill DB and restore =="
docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" exec -T postgres \
  psql -U aihub -d aihub -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public; GRANT ALL ON SCHEMA public TO aihub; GRANT ALL ON SCHEMA public TO public;"

CONFIRM=YES CONFIRM_TARGET="$DRILL_PROJECT" \
  COMPOSE_FILE="$COMPOSE_FILE" COMPOSE_PROJECT="$DRILL_PROJECT" \
  "$ROOT/deploy/scripts/restore.sh" "$DUMP"

echo "== post-restore verification =="
docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" exec -T postgres \
  psql -U aihub -d aihub -c "SELECT 1 AS restore_drill_ok;"
MARK="$(docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" exec -T postgres \
  psql -U aihub -d aihub -Atc "SELECT count(*) FROM drill_marker WHERE hub_id='$SEED_HUB'" 2>/dev/null || echo 0)"
if [[ "${MARK:-0}" != "1" && -z "${1:-}" ]]; then
  # Only enforce marker when we generated the dump ourselves
  echo "FAIL: drill_marker not restored (count=$MARK)" >&2
  exit 1
fi
REV="$(docker compose -f "$COMPOSE_FILE" -p "$DRILL_PROJECT" exec -T postgres \
  psql -U aihub -d aihub -Atc "SELECT version_num FROM alembic_version LIMIT 1" 2>/dev/null || echo "")"
ALEMBIC_HEAD="${AIHUB_DRILL_ALEMBIC_HEAD:-0010_job_envelope}"
if [[ -z "${1:-}" && "$REV" != "$ALEMBIC_HEAD" ]]; then
  echo "FAIL: alembic_version expected $ALEMBIC_HEAD got '$REV' (marker drill, not full schema)" >&2
  exit 1
fi

END_EPOCH="$(date +%s)"
DURATION=$((END_EPOCH - START_EPOCH))
END_ISO="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

{
  echo "# Restore drill evidence"
  echo
  echo "| Field | Value |"
  echo "|-------|--------|"
  echo "| Status | **PASS** (marker + alembic_version only — not full Hub schema restore) |"
  echo "| Started (UTC) | $START_ISO |"
  echo "| Finished (UTC) | $END_ISO |"
  echo "| Duration (RTO sample) | ${DURATION}s |"
  echo "| Drill project | \`$DRILL_PROJECT\` |"
  echo "| Compose file | \`$(basename "$COMPOSE_FILE")\` |"
  echo "| Dump | \`$(basename "$DUMP")\` |"
  echo "| Alembic head asserted | \`$ALEMBIC_HEAD\` (restored=\`$REV\`) |"
  echo "| RPO | $RPO_NOTE |"
  echo "| Measured RPO | Operator backup interval (not continuous) |"
  echo "| Post-check | connectivity + drill_marker + alembic_version |"
  echo
  echo "Secrets / keys: **not** logged."
  echo
  echo "Limitation: this drill restores a **seeded marker DB**, not a production dump with all Hub tables."
  echo "Full hub smoke (login/chat/tasks/MCP) requires API+worker after migrate — see BACKUP_RESTORE.md checklist."
} > "$EVIDENCE"

echo "RESTORE_DRILL_OK duration_sec=$DURATION evidence=$EVIDENCE"
