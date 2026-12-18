# Service architecture audit (Prompt 24) — AS-IS → TO-BE

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-19 |
| Tree | AI-HUB working copy (post Prompts 00–23; dirty vs `e2229db`) |
| Method | Code + Compose + package deps + live pytest subset — **not** prior PROGRESS claims alone |

Russian: [SERVICE_ARCHITECTURE_AUDIT.ru.md](SERVICE_ARCHITECTURE_AUDIT.ru.md).

---

## 1. AS-IS architecture

**Shape:** Modular monolith in one Git monorepo. Deployable processes today:

| Process | Entrypoint | Typical image |
|---------|------------|---------------|
| API | `uvicorn ai_hub_api.main:app` | `Dockerfile.runtime` → api |
| Worker (ARQ) | `arq ai_hub_worker.main.WorkerSettings` | same / artifact variant |
| Bot | `python -m ai_hub_bot.main` | bot |
| Web | Next.js | `Dockerfile.web` |
| Migrate | `python -m ai_hub_core migrate` | one-shot |
| Postgres / Redis | infra | pgvector / redis:7 |

**Logical packages** (`packages/*`) are libraries, not processes. MCP, Agents, Artifacts, Integrations **execute inside the API process** on the request path. The worker process runs **durable job handlers** (PG SoT + Redis/ARQ delivery).

```mermaid
flowchart TB
  Web --> API
  Bot --> API
  IDE --> API
  API --> PG[(PostgreSQL)]
  API --> Redis[(Redis)]
  API --> MCP_in[MCP Manager in-process]
  API --> Agents_in[Agents / tools in-process]
  API --> Art_in[Artifact Factory in-process]
  Worker --> PG
  Worker --> Redis
  Scheduler[scheduler role] --> PG
```

Compose **can** split workers by `AIHUB_WORKER_ROLE` (`docker-compose.scale.yml`: agent, tools, artifact, integrations, coding, scheduler). Before Prompt 24, handler filtering was **not wired** into `run_task` (soft/allow-all for agent).

---

## 2. Failure points (factual)

| Point | Risk |
|-------|------|
| MCP / tool loop in API | Slow/hung MCP tool can block a chat request thread; process shared with REST |
| In-process SessionPool | Pool lost on API restart; max 32 sessions per API instance |
| Ops incident hot cache | In-memory dict + PG — multi-API inconsistency until hydrate |
| Rate limit fallback | In-memory when Redis down — per-instance only |
| Worker without HTTP health | Rely on Redis heartbeat keys; API `/readyz` does not fail closed on missing workers |
| Wrong-pool ARQ delivery | Before Prompt 24 fix: specialized role could still claim any handler |
| Redis loss | New enqueue impaired; PG task rows remain (by design) |
| Postgres loss | Write path fails closed; confirmed rows durable |

---

## 3. Dependency graph (packages)

Enforced by `scripts/check_architecture.py` / `ALLOWED_EDGES`. Apps compose packages. **Integrations → Tasks** allowed; Tasks must not import Integrations (handlers registered at worker start).

Critical sync edges on request path: API → llm → providers; API → mcp_manager; API → agents.

---

## 4. Critical synchronous dependencies

| Call | Sync? | Blocks |
|------|-------|--------|
| Chat LLM completion | yes | request |
| MCP tool invoke from chat | yes (in-request) | request |
| Task enqueue | yes write PG + outbox | short |
| Artifact generate from chat tool | yes unless offloaded to job | request |
| Integration webhook intake | yes → task create | short |

---

## 5. Data / job loss risks

| Store | Durable? | Notes |
|-------|----------|-------|
| `Task` + lease/outbox/inbox | **Yes** (Postgres) | Design: Redis is delivery |
| ARQ job payload | Delivery | Recover via outbox/scheduler |
| MCP session pool | No | Process-local |
| Ops in-memory incidents | Partial | PG upsert path exists; chaos NOT RUN |
| Local IDE jobs dict | No | Redis when available |

Live worker-kill / Redis-blip drills: **NOT RUN** on many hosts (G-07). Unit coverage for lease/outbox exists.

---

## 6. Scaling limits

| Kind | Value | Source |
|------|-------|--------|
| Docs “~5 users” | Marketing / starter scenario | README — **not** a code user census cap |
| `AIHUB_TASK_TENANT_CONCURRENCY` | default **5** | running tasks/hub |
| `AIHUB_TASK_GLOBAL_CONCURRENCY` | default **50** | cluster running tasks |
| LLM `max_concurrent_per_user` | default 4 | budgets |
| MCP sessions | 32 / API process | session_pool |
| Multi-tenant SaaS | unsupported | dedicated Hub DB default |

**1000 registered users** is architecturally plausible with higher concurrency env + more API/worker replicas; **1000 concurrent heavy AI jobs** is a different profile — see CAPACITY_AND_SCALING.md. **Not measured** in this prompt’s load suite on the audit host.

---

## 7. Test coverage problems

| Area | Status |
|------|--------|
| Default pytest (no postgres/LO/live_llm) | Strong unit/integration-lite (~411 historically) |
| Postgres RLS / lease | Marker `postgres` — often skipped without DB |
| Compose E2E / chaos catalog | Scripts exist; drills often **NOT RUN** |
| Load (k6/locust) | Harnesses present; results not production-proven |
| Contract tests as suite | Partial (architecture + hub-ide contract); not full Pact matrix |
| Worker role isolation | **Added** Prompt 24 unit/regression |

---

## 8. TO-BE architecture (strangler)

Keep **one monorepo**. Extract **processes** when scale/security/failure domain requires it — not one microservice per package.

| Plane | Target unit | Near-term |
|-------|-------------|-----------|
| Control | Stateless API replicas | Multi API behind LB; sessions not process-local only |
| Jobs | Durable Job plane (PG + outbox + role pools) | **Enforce** handler↔role; scheduler-only recovery |
| MCP | Separate MCP worker pool + sandboxed STDIO | Stage C; API degrades chat without tools |
| Artifact | `artifact` workers | Already composable; move heavy render off request path |
| Coding | `coding` workers | Docker never on API |
| Integrations | `integrations` workers | Connector isolation |

Libraries remain: llm, skills, memory, core contracts.

---

## 9. Migration plan (no big-bang rewrite)

| Stage | Focus | Prompt 24 delivery |
|-------|-------|-------------------|
| **A** | Audit, docs, contracts, ADR | This doc + sibling engineering docs |
| **B** | Job durability + role isolation | Wire `handler_allowed`; resilience primitives; tests |
| **C** | MCP isolation | Defer full process split; degradation + capability honesty |
| **D** | Heavy workloads | Compose scale profile already; offload more handlers |
| **E** | Horizontal API | Stateless checklist + capacity model |
| **F** | Test pyramid / load / chaos | Markers + harnesses; run what env allows |
| **G** | Docs / positioning | README: ~5 = starter, not hard ceiling |

---

## Prompt 24 code changes (this pass)

1. `handler_allowed` hardened + **peek-before-claim** in `run_task` → `rejected_wrong_pool`
2. `ai_hub_core.resilience` circuit breaker + jitter backoff
3. Pytest markers: unit/integration/contract/regression/e2e/load/chaos
4. Engineering docs suite + acceptance report with honest NOT TESTED

**Not claimed done:** full MCP microservice, k8s, measured 1000 VU load, live chaos PASS.
