# PROGRESS — Prompt 02 (TENANCY / RLS / AUTHZ)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | `tmp/prompts/02_HUB_TENANCY_RLS_AUTHZ.md` |
| Status | **DONE_WITH_LIMITATIONS** |
| Baseline HEAD (pre) | `e2229db` |
| Working tree | dirty (Prompt 00–02 docs + Prompt 02 code); **not pushed** (Rule 10) |

## Scope

Fail-closed data isolation for **supported** topology (dedicated hub + `aihub_app`). Shared multi-tenant remains unsupported.

## Findings confirmed → addressed

| Risk | Action |
|------|--------|
| SF-01 / G-01 RLS + role | Migration `0009`, preflight, dedicated compose default, shared refuse |
| Client hub_id trust | `resolve_hub_id_for_request` + AuthContext from settings/DB role |
| Pool leak | Documented `is_local`; existing pool reuse test |
| Superuser serving traffic | Production startup/worker refuse wrong role |

## Implemented (files)

- `packages/core/src/ai_hub_core/tenancy.py` — glossary + topology gates
- `packages/core/src/ai_hub_core/db_preflight.py` — RLS/role diagnostics
- `packages/core/alembic/versions/0009_tenancy_role_hardening.py`
- `apps/api/.../deps.py`, `factory.py`, `product.py` capabilities
- `apps/worker/.../main.py` startup gates
- `deploy/docker/docker-compose.prod.yml` / `.scale.yml` → `HUB_MODE=dedicated`
- `scripts/diagnose_db_tenancy.py`
- Tests: `test_tenancy_unit.py`, expanded `test_rls_postgres.py`, static `0009` check
- CI: RLS suite + diagnose script
- Docs: `TENANT_ISOLATION`, `SECURITY_FINDINGS`, `UPGRADE_AND_ROLLBACK`, gap register (+ `.ru.md`)

## Tests

| Command | Result |
|---------|--------|
| `pytest tests/test_tenancy_unit.py tests/test_rls_fail_closed_policy.py` | **8 passed** (this host) |
| `pytest -m postgres tests/test_rls_postgres.py` | **NOT RUN** locally (Postgres/`aihub_app` unreachable on audit host) |
| CI postgres service suite | Designed to run on every PR (existing + new cases) |

## Security impact

- Closed P0 data-isolation for **dedicated** path in code + CI harness.
- Residual: operator misconfig (superuser DSN) blocked by preflight in production profile.
- Shared multi-tenant: explicitly **unsupported** (not claimed fixed).

## Migration / rollout

1. `alembic upgrade head` (0009) as admin.
2. `ensure_app_db_role.sh`
3. `DATABASE_URL` → `aihub_app`; `HUB_MODE=dedicated`
4. `diagnose_db_tenancy.py` must report `ok: true`
5. No fail-open policy downgrade

## Known limitations

- Live Postgres adversarial suite not executed on this Windows host (Docker engine NOT VERIFIED).
- Org scope still reserved (not a separate RLS key).
- G-02 (ops in-memory) unrelated — still open P0 elsewhere.

## Next prompt readiness

Prompt **03** (backup/DR) unblocked on tenancy docs. Prompt **04** MCP can assume dedicated GUC/role gates.
