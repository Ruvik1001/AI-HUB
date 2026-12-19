# Tenant / hub isolation

## Scope glossary

| Term | Meaning in AI-HUB |
|------|-------------------|
| **Installation** | One deploy (compose/k8s) and, **recommended**, one dedicated Postgres database |
| **Hub** (`hub_id`) | Primary tenancy boundary on rows + GUC `app.hub_id` |
| **Tenant** | Synonym of hub |
| **Organization** | Reserved; **not** an RLS key — never accept `org_id` from clients as tenancy |
| **Project** | Hub-scoped resource; grants require exact `project_id` (no hub-wide escalate) |
| **User** | Subject inside a hub (`users` row + JWT `sub`) |

Code reference: `ai_hub_core.tenancy.SCOPE_GLOSSARY`.

## Authorization context (server-derived)

1. Process `Settings.hub_id` / `HUB_ID` is authoritative for dedicated installs.
2. Access JWT must carry the same `hub_id`; mismatch → 401.
3. `AuthContext.hub_id` and RLS GUC are set from **settings**, never from request body.
4. Role comes from the **database user row**, not JWT custom claims.
5. Reject top-level body fields `hub_id` / `tenant_id` / `org_id` on sensitive writes (`reject_client_tenancy_fields`).
6. Unauthenticated auth routes (`register` / `login` / `refresh`) use `get_db_hub_scoped` so `app.hub_id` is set before reading/writing `users` under fail-closed RLS (G-P0-01).

## PostgreSQL RLS

- Tenant-owned tables: `ai_hub_core.rls.RLS_HUB_TABLES` (migrations `0008`, `0009`).
- **FORCE ROW LEVEL SECURITY** on each.
- Policy `hub_isolation` is **fail-closed**: empty/missing `app.hub_id` → **zero rows**; inserts for other hubs fail `WITH CHECK`.
- GUC set with `set_config(..., is_local=true)` so pooled connections do not leak hub after commit/rollback.

## Roles

| Role | Purpose |
|------|---------|
| `aihub` | Bootstrap / migrate only (superuser in default images — **bypasses RLS**) |
| `aihub_app` | API + worker (`NOSUPERUSER`, `NOBYPASSRLS`, **no CREATE** on `public`) |

`DATABASE_URL` for app traffic **must** use `aihub_app`. DDL uses `DATABASE_URL_ADMIN`.

Production startup runs DB preflight (`ai_hub_core.db_preflight`) and refuses wrong role unless `AIHUB_SKIP_DB_ROLE_PREFLIGHT=1` (break-glass only).

## Topology

| Mode | Status |
|------|--------|
| `HUB_MODE=dedicated` + dedicated DB | **Supported / recommended** |
| `HUB_MODE=shared` multi-hub one DB | **Unsupported** for commercial deploy; refused unless `AIHUB_ALLOW_SHARED_MULTI_TENANT=1` (lab gates only) |

Prod/scale compose defaults to `dedicated`.

## Workers / background

`run_task` and `recover_stale_tasks` call `set_hub_rls` per hub. Reconciliation uses `AIHUB_RECONCILE_HUBS` or `HUB_ID` — no cross-hub superuser sweep.

## Project grants (MCP)

Project-scoped grants deny when `project_id` context is missing; they do not escalate to hub-wide. Revoke is re-checked immediately before side effect (`pre_side_effect`). See `docs/security/MCP_AUTHORIZATION.md`.

## Diagnostics

```bash
DATABASE_URL=postgresql+asyncpg://aihub_app:…@host/db \
  uv run python scripts/diagnose_db_tenancy.py
```

Output is JSON without passwords. Exit `2` on errors.

## Tests

| Suite | Counts as RLS evidence? |
|-------|-------------------------|
| `tests/test_rls_fail_closed_policy.py`, `test_tenancy_unit.py` | Static / unit only |
| `tests/test_rls_postgres.py` (`pytest -m postgres`) on real Postgres | **Yes** — required in CI |
| `tests/test_auth_rls_postgres.py` register/login/refresh as `aihub_app` | **Yes** — required in CI (G-P0-01) |
| SQLite unit tests | **No** |

## Rollout existing installs

1. `alembic upgrade head` (through `0009`) as migrate role.
2. `./deploy/scripts/ensure_app_db_role.sh`
3. Point API/worker `DATABASE_URL` at `aihub_app`.
4. Set `HUB_MODE=dedicated`, `AIHUB_AUTO_MIGRATE=0` in production.
5. Run `diagnose_db_tenancy.py` — must be `ok: true`.
6. Rollback of policies to fail-open is **not** provided (0009 downgrade is intentional no-op).
