# Service catalog — Prompt 02

**English** | [Русский](SERVICE_CATALOG.ru.md)

Monorepo: one Git repo, multiple deployable processes. Status uses the master-contract vocabulary.

Prompt 02 verified green HEAD: `a0e82a4` (feature `5804f58`). Update PROGRESS.md after each push.

## Deployment units (chosen)

| Unit | Path / image target | Why a process | Data owner | Health | Scale | Status |
|------|---------------------|---------------|------------|--------|-------|--------|
| API / Control Plane | `apps/api` · `Dockerfile.runtime` `api` | HTTP authz, enqueue, product surface | users, conversations, grants, … | `/livez` `/readyz` `/metrics` | horizontal when Redis-backed ephemeral state | PARTIAL — MCP invoke can be remote; device gateway still in-process |
| MCP Gateway | `apps/mcp-gateway` · target `mcp-gateway` | Isolate untrusted STDIO/HTTP MCP | uses MCP tables via RLS | `/livez` `/readyz` | scale separately; crash ≠ API death | VERIFIED unit + compose wiring; live kill drill IMPLEMENTED_NOT_VERIFIED locally (Docker engine may be down) |
| Worker (role-scoped) | `apps/worker` · `worker` / `artifact` | Durable job execution | `tasks`, outbox/inbox | Redis TTL + optional HTTP `:8081` | by role | PARTIAL — package fail-closed + heartbeat loop VERIFIED in code/tests |
| Bot | `apps/bot` | Telegram client | none (API) | process | single | PARTIAL |
| Web | `apps/web` | UI | none | Next | single | PARTIAL |
| Migrate | target `migrate` | DDL once | Alembic | exit code | once | VERIFIED in CI |
| Local Runtime | `apps/local-runtime` | workstation inference | workstation files | loopback health | per machine | PARTIAL (Hub-side) |

**Not extracted as separate processes (intentionally):** Memory, Notifications, Incident/Ops, Agent Runtime libraries — remain packages imported by API/worker until an independent scale/security/failure driver appears ([SERVICE_EXTRACTION.md](../architecture/SERVICE_EXTRACTION.md)).

## Dependency rules

- Apps must not import sibling apps (`tests/test_service_isolation_prompt02.py`).
- Packages follow `ALLOWED_EDGES` (`scripts/check_architecture.py`).
- Cross-process: HTTP (`/api/v1`, MCP gateway `/v1/mcp/*`) or Postgres tasks + outbox. No cross-service table writes outside owner package.

## MCP failure domain

| Mode | Env | Behavior |
|------|-----|----------|
| `inline` | `AIHUB_MCP_EXECUTION=inline` (default for tests) | Compat: McpManager in API process |
| `remote` | `AIHUB_MCP_EXECUTION=remote` + `AIHUB_MCP_GATEWAY_URL` | API calls gateway with timeout; unreachable → tool error, API stays up |

Production Compose defaults to `remote`. Dev Compose defaults to `inline`; enable gateway with profile `full` or `mcp`.

SSRF, circuit breaker, STDIO sandbox policy remain in `ai_hub_mcp_manager` (gateway process).

## Durable jobs

| Capability | Status |
|------------|--------|
| Postgres SoT for tasks | VERIFIED |
| Idempotency on create | VERIFIED |
| Inbox on execute path (idempotency_key) | VERIFIED (code + existing inbox unit tests) |
| Mid-flight heartbeat loop | VERIFIED (code); long-lease chaos IMPLEMENTED_NOT_VERIFIED |
| Worker role package fail-closed | VERIFIED |
| Worker HTTP health | VERIFIED (optional port) |

## Link codes

Redis-backed with process memory fallback (`apps/api/.../link_codes.py`). Multi-replica mint/consume **IMPLEMENTED**; live two-replica drill **NOT RUN** on this PC.

## Compose profiles

```bash
# API only (inline MCP)
docker compose -f deploy/docker/docker-compose.yml up -d postgres redis api

# Full stack including MCP gateway + worker
docker compose -f deploy/docker/docker-compose.yml --profile full up -d

# MCP gateway only (with API set to remote)
AIHUB_MCP_EXECUTION=remote docker compose -f deploy/docker/docker-compose.yml --profile mcp up -d
```

Production: `deploy/docker/docker-compose.prod.yml` (API remote MCP, mcp-gateway health required).

## Horizontal scaling notes (honest)

Do not equate “team of 5” with capacity. Document accounts, concurrent sessions, active jobs, quotas, worker concurrency, rate limits, DB connection budget, queue depth, and **measured** throughput separately. HA multi-replica API is **not** claimed until device gateway is durable and drills pass.
