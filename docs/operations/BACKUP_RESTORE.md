# Backup and restore

## What is backed up

| Asset | Tool | Notes |
|-------|------|-------|
| PostgreSQL | `deploy/scripts/backup.sh` → `pg_dump \| gzip` | Checksum in `.meta.json` |
| Optional ciphertext | Fernet via `AIHUB_BACKUP_KEY` / passphrase | `.sql.gz.enc` |
| Secrets / hub.yaml | **Offline** copy | Not in dump |
| Object / hub-files volume | Volume snapshot or `tar` | Operator-owned |
| Schema version | Alembic head in dump + meta `app_version_hint` | |

## Commands

```bash
# Backup (prod compose)
COMPOSE_FILE=deploy/docker/docker-compose.prod.yml \
  ./deploy/scripts/backup.sh myhub ./backups

# Encrypted
export AIHUB_BACKUP_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
./deploy/scripts/backup.sh myhub ./backups

# Restore (destructive — CONFIRM=YES)
CONFIRM=YES COMPOSE_PROJECT=aihub-myhub \
  ./deploy/scripts/restore.sh ./backups/aihub-myhub-….sql.gz

# Isolated drill (CI / staging)
./deploy/scripts/restore_drill.sh [optional-dump.sql.gz]
```

## Retention

`AIHUB_BACKUP_RETENTION_DAYS` (default 14) — `backup.sh` deletes older dump files. Keep at least one offline/WORM copy outside the retention path.

## Verification checklist

1. `sha256` in `.meta.json` matches file.
2. Decrypt (if encrypted) with same key; plain checksum matches meta.
3. Restore into **isolated** compose project.
4. `SELECT 1` + Alembic current + `/readyz` smoke.
5. Spot-check one tenant row for the hub under test.

## RPO / RTO (measured)

Do **not** treat these as contractual SLAs until measured on your hardware.

| Metric | This environment | Notes |
|--------|------------------|-------|
| RPO | Operator-defined backup interval | Script does not continuous-replicate |
| RTO (restore_drill empty DB) | Measured in CI compose job when Docker available | Local Windows host this hardening pass: Docker engine **unavailable** — drill **NOT RUN** here |
| RTO (full hub files + secrets) | Not measured | Depends on object store + secret retrieval |

See also [DISASTER_RECOVERY.md](DISASTER_RECOVERY.md), [UPGRADE_AND_ROLLBACK.md](UPGRADE_AND_ROLLBACK.md).
