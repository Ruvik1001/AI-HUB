# Upgrade and rollback

## Upgrade (single-node)

1. **Backup** DB + copy `secrets.env` / `hub.yaml` offline:
   ```bash
   COMPOSE_FILE=deploy/docker/docker-compose.prod.yml \
     ./deploy/scripts/backup.sh myhub ./backups
   ```
2. **Pull** the **same digests** promoted from staging (do not rebuild differently for prod).
3. **Migrate once** (Compose `migrate` service or `./deploy/scripts/migrate.sh`).
4. **Roll** API/workers/web to new images; wait for `/readyz`.
5. Record `DEPLOYMENT_VERSION` and image digests in the change ticket.

```bash
export HUB_INSTANCE=myhub POSTGRES_PASSWORD=…
docker compose -f deploy/docker/docker-compose.prod.yml -p aihub-myhub pull   # if using registry
docker compose -f deploy/docker/docker-compose.prod.yml -p aihub-myhub up -d
```

## Rollback — containers vs schema

| Kind | Action | Data impact |
|------|--------|-------------|
| **Container rollback** | Redeploy previous image **digests** | None if schema compatible |
| **Schema rollback** | Restore DB from pre-upgrade dump | Loses writes after backup |
| **Config rollback** | Restore prior `hub.yaml` / secrets | No DB change |

**Never** assume `alembic downgrade` is safe for production. Prefer expand/contract (see `MIGRATIONS.md`) so container rollback works without schema downgrade.

### Container-only rollback

```bash
# Pin previous digests in env, then:
docker compose -f deploy/docker/docker-compose.prod.yml -p aihub-myhub up -d
```

### Schema/data rollback

```bash
CONFIRM=YES COMPOSE_PROJECT=aihub-myhub \
  ./deploy/scripts/restore.sh ./backups/aihub-myhub-<stamp>.sql.gz
# Then start previous container digests
```

## Compatibility

See [COMPATIBILITY_MATRIX.md](COMPATIBILITY_MATRIX.md). API `N` must run against schema from migrate job of release `N` (or expand-compatible `N-1` during dual-write windows).

## Tenancy / RLS (migrations 0008–0009)

After schema upgrade:

1. Ensure migrate job used **admin** DSN (`aihub` / `DATABASE_URL_ADMIN`).
2. Run `./deploy/scripts/ensure_app_db_role.sh`.
3. Point API/worker `DATABASE_URL` at **`aihub_app`** (never superuser).
4. Set `HUB_MODE=dedicated` (prod/scale compose default).
5. Verify: `uv run python scripts/diagnose_db_tenancy.py` → `"ok": true`.

Do **not** alembic-downgrade RLS to fail-open. Schema rollback = restore from backup.
