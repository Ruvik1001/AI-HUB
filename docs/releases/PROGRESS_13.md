# PROGRESS — Prompt 13 (Observability, SLO, capacity, chaos)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | user PROMPT 13 |
| Status | **DONE_WITH_LIMITATIONS** |
| Prod scrape / k6 / Locust / hey | **NOT RUN** |
| Chaos catalog | **NOT RUN** (all C-01…C-10) |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–13 uncommitted) |

## Scope

Diagnosable, measurable Platform ops: OTel-compatible traces, JSON logs + redaction, Prometheus metrics, probes, dashboards/alerts/runbooks, realistic SLOs (no invented 99.9%), load harnesses, chaos catalog with honest NOT RUN, baseline report.

## Findings

| Item | Result |
|------|--------|
| G-16 | **Partial** — wiring + harnesses; prod windows + chaos still open |
| Metrics export gaps | **Mitigated** — latency/tool/mcp/integration/db_pool/leases in prometheus_text |
| Cost/tool/artifact counters | **Wired** at UsageLedger / MCP invoke / ArtifactFactory / webhook ingest |
| Startup probe | **Added** `/startup` + `/startupz` (DB-required) |
| Chaos / load live | **NOT RUN** |

## Implemented

- `metrics.py`: expanded export + `set_worker_leases` / `set_db_pool` / `set_mcp_health` / `record_integration_sync`
- `logging.py`: structured JSON logs with trace/correlation/job/incident + redaction
- `slo.py`: connector_delivery + queue_freshness checks (`insufficient_data` until samples)
- Health: startup probe; middleware route_class includes startup
- Thin wiring: LLM cost events, MCP tool metrics, artifact latency, integration sync, worker leases
- Load: `scripts/load/k6_smoke.js`, `locustfile.py`, `hey_scenarios.sh`
- Chaos: `scripts/chaos/CHAOS_CATALOG.md` + `print_status.py` (all NOT RUN)
- Docs: OBSERVABILITY_AND_SLO(+ru), CAPACITY_AND_LOAD(+ru), PERFORMANCE_BASELINE, dashboards/alerts already present
- Matrix row 20 / G-16 honesty

## Tests

| Command | Result |
|---------|--------|
| `pytest tests/test_observability.py -q` | **12 passed** |
| k6 / Locust / hey against live API | **NOT RUN** |
| Chaos C-01…C-10 | **NOT RUN** |

## SLO (proposed — baseline first)

| SLI | Initial target | Exclusions |
|-----|----------------|------------|
| API availability | 99.0% monthly | Raise only after 30d prod |
| API latency p95 chat | collect 14d then set | health/admin scrapes |
| Task completion | 95% in 30m | dead_letter = operator OK for poison |
| Queue freshness | ≤900s oldest | maintenance drains |
| Connector delivery | 99% accept/dedupe/ignore | signature fail burns |

## Security impact

- Metric label allowlist unchanged; no tenant/job as labels
- Logs/traces redact secrets and prompt bodies
- Probes: liveness never flaps on LLM/MCP; startup/ready require DB semantics

## Known limitations

- No production scrape window yet → SLO checks often `insufficient_data`
- Load/chaos not executed on this host → remain **NOT RUN**
- In-process metrics (not remote OTel collector) unless optional packages installed
- Histogram is avg/max style — true p99 needs scrape+Prom histograms later

## Next

Execute hey/k6 on staging; fill PERFORMANCE_BASELINE percentiles; run chaos C-01…C-04 first; 14d scrape then revise targets.
