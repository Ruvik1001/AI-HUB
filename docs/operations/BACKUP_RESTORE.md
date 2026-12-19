# Backup and restore

**Status:** tooling + CI **marker** drill harness exist (asserts alembic head `0010_job_envelope` + `drill_marker`). Do **not** call backups production-ready until a **full** dump restore + API smoke is **PASS** on staging. Local Windows hosts without Docker engine: live drill **NOT RUN**.

## What is backed up

| Asset | Tool | Notes |
|-------|------|-------|
| PostgreSQL | `deploy/scripts/backup.sh` → `pg_dump \| gzip` | Manifest schema v2 + sha256 |
| Optional ciphertext | Fernet (`AIHUB_BACKUP_KEY` / passphrase) | `.sql.gz.enc`; key **never** in backup dir |
| Hub-files / objects | Optional `AIHUB_HUB_FILES_DIR` tar sidecar | Consistency window may lag dump |
| Secrets / hub.yaml / key | **Offline escrow only** | Not in dump; key fingerprint in manifest |
| Schema / app | `alembic_head` + `app_version_hint` in `.meta.json` | |

## Consistency window

- Postgres dump is a consistent snapshot of the database.
- Object/hub-files capture is separate; new uploads after dump start may be missing or orphaned.
- For tighter RPO: quiesce writers or accept documented gap; continuous WAL/PITR is **not** default.

## Key escrow & rotation

1. Generate: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
2. Store key in offline/WORM escrow **outside** `./backups`.
3. Manifest records `key_fingerprint` (non-secret) for matching rotation.
4. Rotation: encrypt new backups with new key; keep old key until all retained ciphertexts are re-encrypted or expired.
5. `assert_key_not_in_backup_dir` refuses dumps if `*.key` / `secrets.env` sit beside backups.

## Retention

- `AIHUB_BACKUP_RETENTION_DAYS` (default 14).
- `AIHUB_BACKUP_PROTECT_LAST` (default 1) — **never** deletes the newest valid copy even if aged out.
- Valid = dump + matching `sha256` in `.meta.json` when meta exists.
- Offsite/immutable: copy manifests+dumps to WORM/S3 Object Lock (operator); not automated in default script.

## Commands

```bash
# Backup
COMPOSE_FILE=deploy/docker/docker-compose.prod.yml \
  HUB_ID=myhub ./deploy/scripts/backup.sh myhub ./backups

# Encrypted
export AIHUB_BACKUP_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
# keep key offline — not in ./backups
./deploy/scripts/backup.sh myhub ./backups

# Restore (destructive) — dual confirmation
CONFIRM=YES CONFIRM_TARGET=aihub-myhub \
  COMPOSE_PROJECT=aihub-myhub \
  ./deploy/scripts/restore.sh ./backups/aihub-myhub-….sql.gz

# Production-like project names require explicit allow
AIHUB_ALLOW_PROD_RESTORE=1 CONFIRM=YES CONFIRM_TARGET=aihub-prod …

# Isolated drill
./deploy/scripts/restore_drill.sh
```

## Post-restore order

1. Restore dump into **empty** disposable DB.
2. `ensure_app_db_role.sh` if using `aihub_app`.
3. Migrate only if dump behind head (prefer matching release).
4. `uv run python scripts/post_restore_verify.py` (tables/alembic).
5. Start API/worker; `/livez` `/readyz`; login; one chat; one task; artifact download; MCP registry list.
6. Re-attach object volume / apply object sidecar if used.
7. Rotate credentials if incident exposure.

## Restore guards

| Guard | Behavior |
|-------|----------|
| `CONFIRM=YES` | Required |
| `CONFIRM_TARGET` | Must equal `COMPOSE_PROJECT` |
| Production-like name | Refused unless `AIHUB_ALLOW_PROD_RESTORE=1` |
| Drill project `*prod*` | Refused |

## RPO / RTO

| Metric | Value |
|--------|--------|
| RPO | Backup interval (batch). Not continuous. |
| RTO | Measure via `restore_drill.sh` `duration_sec` / evidence file |
| This host (Prompt 03) | Live Docker drill **NOT RUN** — see `docs/releases/RESTORE_DRILL_EVIDENCE.md` |
| CI | `compose` job runs disposable drill when Docker available |

## Release gate

Backup/DR is **not** a production release gate PASS until evidence shows **PASS** for restore drill. Unit crypto/prune tests alone are insufficient.
