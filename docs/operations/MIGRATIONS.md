# Database migrations

## Control plane

- **Authoritative tool:** Alembic under `packages/core/alembic`
- **Production:** one-shot `migrate` container / `python -m ai_hub_core migrate`
- **API:** `AIHUB_AUTO_MIGRATE=0` so replicas never race DDL
- **Local dev:** `AIHUB_AUTO_MIGRATE=1` (default) on API startup
- **Lock:** `ai_hub_core.migrate.upgrade_head` takes a Postgres `pg_try_advisory_lock` — second concurrent migrate fails with `migrate_lock_busy` (SQLite/dev skips lock)
- **Expand/contract:** additive columns/tables first; drop/rename only in a later release after readers upgraded
- **Down-migrations:** **not** promised safe unless a release explicitly verifies and documents them — prefer restore-from-backup + forward-fix
- **One job:** production runs migrate once (`deploy/scripts/migrate.sh`); API keeps `AIHUB_AUTO_MIGRATE=0`
- **Backup preflight:** take `backup.sh` before prod migrate
- **Supported N:** upgrade from the previous **one** released minor/pilot line (see compatibility matrix); older = best-effort restore path only

```bash
# Inside migrate image / venv
python -m ai_hub_core migrate --database-url "$DATABASE_URL"
python -m ai_hub_core current --database-url "$DATABASE_URL"
```

## Expand / contract discipline

1. **Expand:** add nullable columns / new tables; deploy code that writes both old+new or only new with defaults.
2. **Migrate data** (batched) if needed.
3. **Contract:** drop old columns/tables only in a **later** release after all readers upgraded.

Destructive changes in the same release as a hard reader cutover require a maintenance window and tested restore.

## Multi-replica rule

Only **one** migrate job per environment per release. Gate on `service_completed_successfully` before starting API/workers.
