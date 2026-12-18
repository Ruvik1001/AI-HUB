# Performance baseline

**Status:** measurements recorded only when actually run. No invented p95/RPS/99.9% claims.

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Commit | `e2229db` (+ Prompt 13 dirty tree) |
| Host | local Windows 10 / CI-class (see rows) |
| Config | `LLM_MOCK` / sqlite or local PG as noted |

## Measured this session

| Scenario | Method | Result | Notes |
|----------|--------|--------|-------|
| Observability unit suite | `pytest tests/test_observability.py -q` | see PROGRESS_13 | latency/error not product p95 |
| API `/health` via ASGI test client | pytest `test_health_metrics_http` | PASS functionally | **not** load p50/p95/p99 |
| k6 smoke | `scripts/load/k6_smoke.js` | **NOT RUN** | needs live API + optional TOKEN |
| Locust | `scripts/load/locustfile.py` | **NOT RUN** | |
| hey | `scripts/load/hey_scenarios.sh` | **NOT RUN** | |
| Chat sync load | — | **NOT RUN** | |
| Streaming chat | — | **NOT RUN** | |
| Task enqueue / worker throughput | `scripts/load_test_tasks.py` optional | **NOT RUN** this session | |
| MCP calls under load | — | **NOT RUN** | |
| Artifact generation load | — | **NOT RUN** | |
| Integration webhooks load | — | **NOT RUN** | |
| Concurrency / fairness / budget | unit coverage elsewhere | **NOT RUN** as load | |
| Resource usage (CPU/RSS) under load | — | **NOT RUN** | |

## Placeholder columns for a real run

When you run hey/k6/locust, fill:

| Scenario | p50 | p95 | p99 | throughput | error_rate | CPU% | RSS | host | commit |
|----------|-----|-----|-----|------------|------------|------|-----|------|--------|
| /health | — | — | — | — | — | — | — | — | — |
| chat | — | — | — | — | — | — | — | — | — |
| task enqueue | — | — | — | — | — | — | — | — | — |

## Rules for public posts

- Do **not** invent p95 latency, RPS, or “X% cheaper than ChatGPT” figures
- If a number appears in marketing drafts, it must have a row above with command + host + commit
- Prefer linking to pytest and health checks over microbenchmark theater

## Capacity model

See [CAPACITY_AND_LOAD.md](../operations/CAPACITY_AND_LOAD.md). Vertical worker+LibreOffice first; horizontal workers next; split API only after pool/CPU evidence.
