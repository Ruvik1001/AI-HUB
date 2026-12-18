# Tenant / hub isolation

## Model

- Each row of tenant-owned tables carries `hub_id`.
- PostgreSQL **FORCE ROW LEVEL SECURITY** with policy `hub_isolation`.
- Policy is **fail-closed** (migration `0008`): missing/empty `app.hub_id` matches **no** rows.
- GUC `app.hub_id` is set transaction-locally via `set_config(..., is_local=true)` from trusted JWT/`HUB_ID` on the server — never from client-supplied body fields alone.

## App DB role

| Role | Purpose |
|------|---------|
| `aihub` | Bootstrap / migrate (superuser in default images — **bypasses RLS**) |
| `aihub_app` | API + worker runtime (`NOSUPERUSER`, `NOBYPASSRLS`) |

Compose `DATABASE_URL` must use **`aihub_app`**. Migrate uses `DATABASE_URL_ADMIN` / `aihub`.

## Workers

`run_task` and `recover_stale_tasks` call `set_hub_rls` before queries. Reconciliation iterates `AIHUB_RECONCILE_HUBS` or `HUB_ID` (no cross-hub superuser sweep).

## Single-tenant self-hosted

Use `HUB_MODE=dedicated` and one `HUB_ID`. RLS still applies (defense in depth). Dedicated DB per hub remains recommended for multi-hub fleets.

## Tests

- Static: `tests/test_rls_fail_closed_policy.py`
- Live Postgres: `tests/test_rls_postgres.py` (`pytest -m postgres`)
