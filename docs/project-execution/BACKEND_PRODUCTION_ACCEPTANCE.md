# Backend production acceptance — Prompt 03

**English** | [Русский](BACKEND_PRODUCTION_ACCEPTANCE.ru.md)

Verdict: **NOT READY FOR PRODUCTION** as a commercial shared multi-tenant SaaS. Suitable for **controlled dedicated-hub pilot** only where operators accept the open P1 evidence gaps below.

Audited implementation SHAs (update after each Prompt 03 push):

| Iter | SHA | Workflow |
|------|-----|----------|
| 03a Auth RLS | `07dae91` | [50424909999](https://github.com/Ruvik1001/AI-HUB/actions/runs/50424909999) success |
| 03b Readyz + restore honesty | `3c6aafc` | [50425440636](https://github.com/Ruvik1001/AI-HUB/actions/runs/50425440636) success |
| 03c ARQ + acceptance | `57478e2` | [50426030115](https://github.com/Ruvik1001/AI-HUB/actions/runs/50426030115) success |

## Criterion matrix

| Area | Status | Evidence | Open gap |
|------|--------|----------|----------|
| Auth under fail-closed RLS (`aihub_app`) | VERIFIED | `get_db_hub_scoped`; `tests/test_auth_rls_postgres.py` in CI | none for dedicated hub |
| Production `/readyz` Redis+worker | VERIFIED | `tests/test_readyz_production.py`; prod compose profile | soft escapes must stay break-glass |
| `/livez` independent | VERIFIED | same suite | — |
| MCP off API request path | PARTIAL | Prompt 02 gateway + unit; live kill/OOM | live kill NOT RUN (Docker engine) |
| MCP SSRF / STDIO sandbox / circuit | PARTIAL | unit tests in mcp_manager; threat model in security docs | container escape chaos NOT RUN |
| Tool output ≠ policy authority | PARTIAL | grants + policy engine; prompt-injection boundaries documented | adversarial suite incomplete |
| Durable jobs PG SoT / lease / inbox | PARTIAL | unit + `test_jobs_pg_lease` / inbox tests | worker kill compose chaos NOT RUN |
| Live ARQ enqueue (no `AIHUB_SKIP_ARQ`) | VERIFIED | `tests/test_arq_enqueue_live.py` + CI step on `57478e2` | full worker consume + restart drill NOT RUN |
| Restore drill | PARTIAL | CI marker drill asserts `0010_job_envelope` | full Hub dump + API smoke NOT RUN locally |
| Measured RPO/RTO | NOT_IMPLEMENTED | CI duration is RTO **sample** for marker DB only | staging dump interval = RPO |
| Observability (logs/metrics/traces IDs) | PARTIAL | `/metrics`, snapshot, correlation in core | no measured SLOs as norms |
| Capacity / load profiles | NOT_IMPLEMENTED | profiles listed below; no reproducible load PASS | do not claim user counts |
| Shared multi-tenant SaaS | NOT_IMPLEMENTED | topology refuse without lab flag | adversarial gates open |
| P0 security/data-loss | none open after 03a | — | P1 isolation/DR evidence remain |

## Capacity profiles (definitions only — not measured)

| Profile dimension | Document for each test | Claim allowed? |
|-------------------|------------------------|----------------|
| Registered users | N accounts in DB | only after load report |
| Concurrent API sessions | concurrent HTTP clients | only after load report |
| WebSocket connections | if enabled | only after load report |
| Concurrent agent jobs | active RUNNING tasks | only after load report |
| MCP executions | concurrent gateway calls | only after load report |
| Artifact / integration jobs | worker role concurrency | only after load report |

Hardware, DB size, worker count, provider, rate limits, and results must appear in any future load report. Absent that: **no capacity claim**.

## Deployable processes (from Prompt 02)

API, mcp-gateway, worker (role-scoped), bot, web, migrate, local-runtime — see [SERVICE_CATALOG.md](SERVICE_CATALOG.md).

## Commands (profiles)

```bash
# Dev (DB-only readyz)
AIHUB_EXECUTION_PROFILE=dev docker compose -f deploy/docker/docker-compose.yml up -d

# Full + MCP gateway
docker compose -f deploy/docker/docker-compose.yml --profile full up -d

# Production-like
docker compose -f deploy/docker/docker-compose.prod.yml up -d

# Marker restore drill (not full Hub DR)
./deploy/scripts/restore_drill.sh
```

## Decision

| Question | Answer |
|----------|--------|
| READY FOR PRODUCTION? | **No** |
| Why | Open P1: live MCP/worker chaos, full restore+API smoke, measured capacity, shared tenancy |
| Pilot OK? | Dedicated hub + `aihub_app` + production readyz + operator accepts DR/chaos gaps |
