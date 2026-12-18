# Observability and SLO

AI-HUB ships OpenTelemetry-**compatible** tracing and low-cardinality metrics without requiring the OTel SDK at runtime. Optional `opentelemetry` packages bridge spans when installed.

## Propagation

Safe fields travel API → ARQ baggage → worker → result:

| Field | Source | Notes |
| --- | --- | --- |
| `trace_id` | `X-Trace-Id` / W3C `traceparent` | Generated if missing |
| `correlation_id` | `X-Correlation-Id` | Short id for support |
| `job_id` | task UUID | Not a metric label |
| `tenant_id` | hub_id | Not a secret; not a metric label |
| `project_id` | when known | Structured logs/events only |
| `actor_type` | user\|worker\|system\|integration | |
| `provider` / `tool_name` | when known | Metrics use `provider` / `tool_class` |
| `deployment_version` | `AIHUB_DEPLOYMENT_VERSION` / `GIT_SHA` | On every 5xx-capable response |

**Never** in telemetry by default: prompt bodies, source code, credentials, raw tool output, full token strings.

## Cardinality

Metric labels are an allowlist (`service`, `route_class`, `method`, `status_class`, `handler`, `provider`, `tool_class`, `outcome`, `error_class`). Tenant/user/job/project/trace ids are **forbidden** as labels. Cost breakdowns by tenant live in structured cost events (`ai_hub_core.observability.cost`).

## Health

| Endpoint | Meaning |
| --- | --- |
| `GET /livez` | Process up — **no** dependency checks |
| `GET /startup` (`/startupz`) | Startup — **DB required**; Redis informational (K8s startupProbe) |
| `GET /readyz` | DB required; Redis + worker heartbeat reported |
| `GET /health` | Aggregated status + `deployment_version` |
| `GET /metrics` | Prometheus text |
| Worker | Redis `aihub:worker:heartbeat` (liveness), `aihub:worker:ready` (intake) |

Liveness must **not** flap on temporary LLM/MCP degradation.

## Metrics (RED / USE-ish)

- RED: `aihub_http_requests_total`, `aihub_http_latency_ms_avg`, job outcomes
- Queue: `aihub_queue_oldest_age_seconds`, `aihub_queue_depth`, `aihub_worker_leases`, retries
- Tools: `aihub_tool_calls_total`, timeouts, `aihub_mcp_health`, provider rate limits
- Artifacts: render count/latency by outcome
- Integrations: `aihub_integration_sync_total` (success|deduped|fail|ignored)
- DB: `aihub_db_pool` (checked_out / size)
- Cost/tokens: by **provider** only on metrics; detailed rollups via cost events
- Logs: `ai_hub_core.observability.logging.structured_log` — JSON with trace/correlation/job/incident IDs; redacted attrs

## SLI / SLO (baseline-driven — not marketing)

Baselines from current CI + unit/integration posture (2026-12-18). Targets are **starting** objectives; revise after production measurement windows.

| Area | SLI | Baseline (today) | Initial SLO target | Error budget note |
| --- | --- | --- | --- | --- |
| API availability | Non-5xx ratio on `/api/*` | Local/CI: no sustained 5xx under mock LLM; production unmeasured | **99.0%** monthly (not 99.99%) | Raise only after 30d prod data |
| API latency | p95 route_class=chat | Unmeasured in prod; CI unit only | **Collect 14d** then set (no invented ms) | Exclusions: health probes, authenticated admin scrapes |
| Job completion / task completion | Jobs reaching `completed` or terminal within deadline | Claim/lease + fault tests green | **95%** of queued jobs finish or terminal within 30m | Dead-letter is operator success for poison |
| Queue freshness | Oldest queued/retry age | Gauge wired from worker reconciliation | **≤ 900s** when workers healthy | Exclude planned drains / maintenance windows |
| MCP execution | Successful invoke when grant+ready | Soft-fail with correlation; circuit breaker | **90%** when server `ready` | Exclude `circuit_open` / denied grants |
| Artifact generation | Render success (schema+QA path) | Visual QA pipeline shipped; LO optional | **90%** when renderer healthy | Stub/unavailable renderer → degrade not silent OK |
| Connector delivery | Webhook→task idempotent accept | Dedupe tests green; metric wired | **99%** accepted, deduped, or ignored | Signature fail burns; duplicate ≠ failure |

### How to measure

1. Scrape `/metrics` + log `trace_id` on 5xx.
2. Weekly review: burn rate vs table above.
3. Update this doc with measured p95 / availability — do not invent 99.99%.
4. Operator snapshot includes executable checks: `GET /api/v1/observability/snapshot` → `slo` (`ai_hub_core.observability.slo`). Returns `insufficient_data` until minimum samples; never invents green.

## Alerts & dashboards

- Rules: `ops/observability/alerts.yaml` (each has `runbook`)
- Dashboard: `ops/observability/dashboard.json`
- Dedup / severity routing / maintenance: `ai_hub_core.observability.alerts.AlertManager`
- Capacity / load harnesses: [CAPACITY_AND_LOAD.md](CAPACITY_AND_LOAD.md)
- Chaos catalog (unrun = NOT RUN): `scripts/chaos/CHAOS_CATALOG.md`

## Errors

- **User-visible:** code + short message + `correlation_id` / `trace_id`
- **Operator:** exception type + scrubbed detail + `deployment_version` via `sanitize_error`

## Incidents / postmortems

Incident public payload includes timeline, evidence refs, related deploys, affected projects, suggested action, final resolution.  
Template: `docs/operations/postmortems/TEMPLATE.md` (blameless).

## Operator APIs

- `GET /api/v1/observability/snapshot?trace_id=`
- `GET /api/v1/tasks/ops/reconciliation`
