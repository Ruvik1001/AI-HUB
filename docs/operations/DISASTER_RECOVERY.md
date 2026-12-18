# Disaster recovery plan

## Scope

Recovery of a single self-hosted hub (Postgres + compose + offline secrets + optional hub-files). Multi-region active/active is **out of scope**.

## Severity classes

| Class | Example | Action |
|-------|---------|--------|
| S1 | Disk loss / DB corruption | Restore latest **verified** dump + escrow secrets; roll images by digest |
| S2 | Bad migrate / app bug | Container rollback if schema expand-compatible; else restore dump |
| S3 | Accidental delete | PITR only if continuous backup exists (**not** default) |

## Order of recovery

1. Retrieve offline `secrets.env`, `hub.yaml`, `AIHUB_BACKUP_KEY` (escrow — not from backup media).
2. Stand up **disposable** Postgres (same major) — never restore into live prod without change ticket + `AIHUB_ALLOW_PROD_RESTORE=1`.
3. `CONFIRM=YES CONFIRM_TARGET=<project> ./deploy/scripts/restore.sh …`
4. `ensure_app_db_role.sh`; point runtime at `aihub_app`.
5. Migrate only if dump behind head.
6. `scripts/post_restore_verify.py` then start API/worker/web on known digests.
7. Verify `/livez`, `/readyz`, login, chat, one job, artifact download, MCP registry metadata.
8. Re-attach object storage / hub-files from sidecar tar or volume snapshot.
9. Rotate credentials that may have been exposed.

## Consistency / RPO

Batch `pg_dump` + optional object tar. Objects may diverge within the capture window. Document accepted RPO as backup interval.

## Evidence

- CI disposable drill: `.github/workflows/ci.yml` compose job.
- Written summary: `docs/releases/RESTORE_DRILL_EVIDENCE.md` (PASS only when drill succeeded; otherwise **NOT RUN**).

## Alerts

Treat backup job non-zero exit as paging-worthy (no silent success). Wire to existing ops alerts when cron is enabled (`ops/observability/alerts.yaml` — add backup_failed rule if missing).

See [BACKUP_RESTORE.md](BACKUP_RESTORE.md), [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md).
