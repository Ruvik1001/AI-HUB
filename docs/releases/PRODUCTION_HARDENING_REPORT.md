# Production hardening report

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Baseline HEAD (pre-work) | `05a06c7` (Prompt 15 RC) |
| Focus | P0 RLS fail-closed + app role; backup crypto; worker GUC; docs |
| Local Docker | **Unavailable** this pass (engine not running / Desktop missing) |
| CI Postgres | Used for RLS suite after push |

## Starting state

- RLS policies **fail-open** when `app.hub_id` unset (`OR … IS NULL`) — SF-01 / R-03.
- API/worker connected as bootstrap superuser `aihub` → **RLS bypassed** even with FORCE.
- Worker `run_task` did not set `app.hub_id`.
- Backup had checksum meta but optional encryption / retention incomplete.
- Prompt 15 recommendation: `READY_FOR_LIMITED_BETA`.

## Problems found (confirmed in code)

1. Fail-open RLS NULL bypass in 0002/0004/0005.
2. Superuser DB role for runtime traffic.
3. Worker missing RLS GUC; reconciliation assumed cross-hub visibility.
4. Seed/migrate paths need admin vs app role split.
5. Backup encryption not first-class; RPO/RTO not measured locally (Docker down).

## Fixes shipped this pass

| Change | Modules |
|--------|---------|
| Migration `0008_rls_fail_closed` | `packages/core/alembic/versions/0008_*.py` |
| `ai_hub_core.rls` helpers | `packages/core/src/ai_hub_core/rls.py` |
| API deps + seed set GUC | `apps/api/.../deps.py`, `factory.py` |
| Worker set GUC + per-hub reconcile | `apps/worker/.../main.py` |
| Compose `aihub_app` + init script | `deploy/docker/docker-compose.yml`, `postgres/init-app-role.sh` |
| `ensure_app_db_role.sh` | `deploy/scripts/` |
| Backup Fernet + retention | `backup_crypto.py`, `backup.sh` |
| Postgres RLS tests + CI step | `tests/test_rls_*.py`, `.github/workflows/ci.yml` |
| Docs | `TENANT_ISOLATION`, `BACKUP_RESTORE`, `DISASTER_RECOVERY`, `INCIDENT_RESPONSE`, `MCP_SECURITY`, `PRODUCTION_READINESS` |

## Tests run (this host)

| Command | Result |
|---------|--------|
| `pytest tests/test_rls_fail_closed_policy.py tests/test_backup_crypto.py` | **PASS** |
| `pytest -m "not postgres and not libreoffice"` | **296 passed, 1 skipped, 7 deselected** |
| Live `test_rls_postgres` | **SKIPPED** (no reachable aihub_app Postgres locally; Docker engine down) |
| Compose up / restore_drill | **NOT RUN** locally — CI compose job remains the evidence path |

## Remaining risks / debt

- P1+: GitHub real PR workflow, LibreOffice visual QA, load smoke, IDE signing — not completed this pass.
- Existing installs must run `0008` + `ensure_app_db_role` + switch `DATABASE_URL` to `aihub_app`.
- Prod/scale compose files may still reference `aihub` until updated in follow-up.
- Object-storage backup consistency not automated.

## Status (evidence-based)

**`READY FOR LIMITED BETA`**

Not elevated to single-tenant production on this host because restore drill / Compose were not executed here. After CI green on RLS suite + restore_drill job, operators may treat **single-tenant dedicated DB** as candidate for internal production with completed backup drill on their infra.

**Not** `READY FOR MULTI-TENANT PRODUCTION` until shared-DB ops run `aihub_app` everywhere and chaos/pool tests are green on staging.
