# Service architecture acceptance (Prompt 24)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-19 |
| Recommendation | **PARTIAL delivery** — Stage A/B foundations; not full platform rewrite |
| Architectural maturity | **Improving modular monolith** (not multi-service mesh) |
| Production readiness | Unchanged from Prompt 23: **READY FOR LIMITED BETA** only |

## 1. Before

Modular monolith; API embeds MCP/agents/artifacts; workers with soft roles; durable PG jobs; docs said “~5 users”.

## 2. Changed this pass

- Wired **handler↔role** peek-before-claim (`rejected_wrong_pool`)
- Hardened `handler_allowed` for specialized pools
- `ai_hub_core.resilience` circuit breaker + jitter
- Pytest markers for pyramid layers
- Full engineering doc set listed in Prompt 24 §14
- README positioning: starter ≠ hard census cap
- ADR-009

## 3–5. Services vs libraries

| Extracted as process | Remains library |
|----------------------|-----------------|
| API, worker roles, bot, web, migrate (pre-existing) | llm, skills, memory, mcp_manager (in-API until Stage C), artifact_factory (partial) |
| Role isolation enforced | — |

## 6–8. Interaction / durability / failures

See INTER_SERVICE_CONTRACTS, JOBS_AND_RECOVERY, FAILURE_DOMAINS. Live chaos **NOT TESTED**.

## 9. Horizontal scaling

Compose scale profile + capacity model. Multi-API / 1000 VU **NOT TESTED**.

## 10. Remaining limits

MCP still in API process; echo multitask theater (G-05); Cosign UNVERIFIED; Electron IDE NOT READY; measured load NOT RUN.

## 11–13. Tests added / run

| Test | Result |
|------|--------|
| `tests/test_worker_role_isolation.py` + resilience + mcp_degradation | **22 passed** (this session) |
| `check_architecture` / `check_docs_ru` | **OK** |
| Full suite / postgres / load / chaos / e2e | NOT re-run entire 411 here; load/chaos **NOT RUN** |

## Acceptance criteria matrix

| Criterion | Status |
|-----------|--------|
| Independent entrypoints for critical workloads | **PARTIAL** (workers/API/bot; MCP not separate process) |
| MCP not hard dependency of API chat | **PARTIAL** (degrades; still in-process) |
| One MCP server crash isolation | **NOT TESTED** live |
| Coding / artifact isolated processes | **PARTIAL** (compose roles; coding opt-in) |
| Jobs survive worker fail | **PARTIAL** (unit/design; live kill NOT TESTED) |
| No undocumented cross-service imports | **PASS** (architecture check) |
| Versioned contracts | **PARTIAL** |
| Multi API instances | **NOT TESTED** |
| Timeout / breaker / backpressure / leases | **PARTIAL** (breaker unit PASS; more in tasks package) |
| No hard 5-user census limit | **PASS** (docs fixed; concurrency is env policy) |
| 1000+ accounts architecturally envisioned | **PASS** (capacity doc) |
| 1000 VU load tested | **NOT TESTED** / **FAIL** if claimed |
| Unit/integration/contract/regression/e2e/load/chaos | **PARTIAL** (unit+regression added; e2e/load/chaos NOT TESTED) |
| Security RLS / MCP sandbox / no shared superuser runtime | **PARTIAL** (prior work; postgres suite often skipped locally) |
| Docs match code | **PASS** for this pass’s honesty |

## Commands (auditor)

```text
.\.venv\Scripts\python.exe -m pytest -q tests/test_worker_role_isolation.py tests/test_resilience.py tests/test_mcp_degradation.py
.\.venv\Scripts\python.exe scripts/check_architecture.py
.\.venv\Scripts\python.exe scripts/check_docs_ru.py
```

## Scores (honest)

| Dimension | Score |
|-----------|-------|
| Architectural maturity | 6/10 (clear path, incomplete extraction) |
| Fault tolerance | 5/10 (durable jobs design; live chaos missing) |
| Test coverage | 6/10 unit; low live E2E/load |
| Security | 6/10 dedicated path; shared MT unsupported |
| Scalability | 5/10 knobs exist; unmeasured |
| Production readiness | Limited beta only |

Russian: [SERVICE_ARCHITECTURE_ACCEPTANCE.ru.md](SERVICE_ARCHITECTURE_ACCEPTANCE.ru.md).
