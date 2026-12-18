# Production hardening report

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Baseline HEAD (pre-work) | `05a06c7` (Prompt 15 RC) |
| Focus | P0 RLS + backup; P1 GitHub draft-PR path, MCP regression, durable jobs evidence |
| Local Docker | **Unavailable** this pass (engine not running / Desktop missing) |
| CI Postgres | Used for RLS suite after push |

## Starting state

- RLS policies **fail-open** when `app.hub_id` unset (`OR … IS NULL`) — SF-01 / R-03.
- API/worker connected as bootstrap superuser `aihub` → **RLS bypassed** even with FORCE.
- Worker `run_task` did not set `app.hub_id`.
- Backup had checksum meta but optional encryption / retention incomplete.
- GitHub issue intake used handler **`echo`** despite lifecycle plan (theater).
- Prompt 15 recommendation: `READY_FOR_LIMITED_BETA`.

## Fixes shipped

### P0 (prior pass)

| Change | Modules |
|--------|---------|
| Migration `0008_rls_fail_closed` | `packages/core/alembic/versions/0008_*.py` |
| `ai_hub_core.rls` helpers | `packages/core/src/ai_hub_core/rls.py` |
| API deps + seed set GUC | `apps/api/.../deps.py`, `factory.py` |
| Worker set GUC + per-hub reconcile | `apps/worker/.../main.py` |
| Compose `aihub_app` + init script | `deploy/docker/…`, `postgres/init-app-role.sh` |
| Backup Fernet + retention | `backup_crypto.py`, `backup.sh` |
| Postgres RLS tests + CI step | `tests/test_rls_*.py`, `.github/workflows/ci.yml` |

### P1 (this pass)

| Change | Modules |
|--------|---------|
| GitHub Issue → Draft PR workflow | `github_workflow.py`, handler `github_issue_draft_pr`, `task_intake.py` |
| Token inject at execute (not in checkpoint) | `TaskService._resolve_github_token` |
| CREATE_PR supports `draft` | `connectors/github.py` |
| MCP security regression suite | `tests/test_mcp_security_regression.py` (SSRF, scrub, pre_side_effect revoke) |
| Durable jobs Redis/PG evidence (unit) | `tests/test_jobs_redis_pg_evidence.py` |
| Docs + RU siblings | `GITHUB_ISSUE_DRAFT_PR(.ru).md`, FINAL_ACCEPTANCE, KNOWN_LIMITATIONS |

## Tests run (this host)

| Command | Result |
|---------|--------|
| `uv run pytest tests/test_github_issue_draft_pr.py tests/test_mcp_security_regression.py tests/test_jobs_redis_pg_evidence.py tests/test_integrations_framework.py tests/test_task_handlers.py` | **25 passed** |
| Live `test_rls_postgres` / Compose restore_drill | **NOT RUN** locally (Docker down) |

## Remaining risks / debt

- Scenario 7 still **PARTIAL**: draft PR yes; sandbox **tests before PR** not implemented.
- LibreOffice visual QA, load smoke, IDE signing — not this pass.
- Existing installs must run `0008` + `ensure_app_db_role` + switch `DATABASE_URL` to `aihub_app`.
- Live Redis/ARQ chaos still CI/staging-only.

## Status (evidence-based)

**`READY FOR LIMITED BETA`**

IDE repo: already synced at `b2494fc` on `origin/main` (no IDE changes this pass).

**Not** `READY FOR MULTI-TENANT PRODUCTION` until shared-DB ops run `aihub_app` everywhere and chaos/pool tests are green on staging.
