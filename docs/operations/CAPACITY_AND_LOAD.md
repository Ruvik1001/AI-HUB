# Capacity model and load scenarios

Baselines first — **do not** invent RPS or 99.9% claims. Record measured numbers in [PERFORMANCE_BASELINE.md](../engineering/PERFORMANCE_BASELINE.md).

## Small-team load profile (starting point)

| Actor | Concurrent users | Notes |
| --- | --- | --- |
| Login / session | 1–5 | Auth + CSRF cookies |
| Chat (sync, mock LLM) | 2–5 | Real provider: lower concurrency until p95 known |
| Chat streaming | 1–3 | SSE; measure separately |
| Task enqueue | 1–5 | ARQ + DB leases |
| Worker throughput | 1 worker × N jobs | Scale workers before sharding Redis |
| MCP invokes | 1–2 | Grant + ready server required |
| Artifact render | 1 | CPU/LibreOffice bound |
| Integration webhooks | burst 10/s short | Idempotent fingerprint |

## Harnesses in repo

| Tool | Path | Status |
| --- | --- | --- |
| k6 | `scripts/load/k6_smoke.js` | Script ready; run **NOT RUN** until executed |
| Locust | `scripts/load/locustfile.py` | Script ready; run **NOT RUN** until executed |
| hey | `scripts/load/hey_scenarios.sh` | Script ready; run **NOT RUN** until executed |
| Task sketch | `scripts/load_test_tasks.py` | Inline/dev only |

## What to measure

- p50 / p95 / p99 latency per `route_class` (`/metrics` avg + load tool percentiles)
- Throughput (req/s, jobs/min)
- Error rate (4xx vs 5xx)
- Queue depth / oldest age / worker leases
- Token/cost (provider labels only)
- CPU / RSS / DB pool checked_out

## Fairness / budgets / concurrency

- Task fairness: hub fair-pick + lease heartbeats (see durable jobs)
- Budget: `BudgetGuard` + UsageLedger — load tests must not bypass reservation
- Concurrency limits: observe `aihub_worker_leases` vs configured worker concurrency before adding services

## Bottlenecks before new services

1. DB pool exhaustion (`aihub_db_pool{outcome="checked_out"}`)
2. Queue age climbing under constant enqueue
3. Single worker lease saturation
4. Provider rate limits / MCP circuit open
5. Artifact renderer CPU / LibreOffice

Vertical first (CPU/RAM for worker+LibreOffice), then horizontal workers sharing Redis/DB. Split API only after metrics show API CPU or connection saturation — not beforehand.

## Chaos

See `scripts/chaos/CHAOS_CATALOG.md`. Unrun = **NOT RUN**.
