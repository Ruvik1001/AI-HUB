# Operations & Incidents

24/7 ops foundation: telemetry ingest → normalized incidents → evidence-backed triage → **allowlisted** remediation only (L0–L4).

Package: `packages/ops` (`ai-hub-ops`). Migration: Alembic `0005` (`ops_incidents`, `ops_telemetry_events` + RLS).

**Status: beta.** Self-healing stays beta until multi-process chaos and live alert integration PASS. Unit path: normalize → incident → allowlisted runbook → verify (handlers simulated).

## Principles

- Severity comes from **explicit service policy**, not a single error or model guess. Policy overlays are operator-registered only — the model cannot promote autonomy.
- Remediation is **never** free-form shell/SSH on production. Runbooks are versioned, parameterized, tested, and permission-bound. Alert text never constructs commands.
- Incidents and delivery fingerprints persist in **PostgreSQL**; API hydrates open incidents after restart.
- Hypotheses must cite **evidence ids** and **confidence**; missing telemetry → low confidence, no invented root cause.
- Verification may require a **stability window** (`stability_samples` / `health_samples`).
- Self-improvement may open PRs for runbooks/tests/docs/code; it **cannot** change policy, secrets, system prompt, security boundaries, or autonomy level.

## Action levels

| Level | Meaning |
|-------|---------|
| L0 | Read-only diagnostics |
| L1 | Reversible allowlisted runbooks (blast radius, cooldown, post-check) |
| L2 | Isolated branch/PR (no merge) |
| L3 | Merge/deploy — human approval by default |
| L4 | Destructive / IAM / network / secrets — approval always |

Emergency kill switch: `AIHUB_OPS_KILL_SWITCH=1` or `POST /api/v1/ops/kill-switch`.

## Ingest sources (wave 1)

- Sentry (errors / releases / issue events)
- OpenTelemetry (traces / metrics / log correlation bundles)
- Prometheus Alertmanager (or compatible webhook)
- GitHub Actions / GitLab CI deployment events

All normalize to `TelemetryEvent` → correlation → `IncidentRecord`.

Guards: HMAC/token signatures, replay window, delivery dedup, rate limits, dead-letter queue.

## Workflow (10 steps)

1. Receive event  
2. Validate source / service / environment  
3. Deduplicate + correlate  
4. Build timeline + context (logs/traces/metrics/deploy/runbooks)  
5. Classify severity via policy (multi-signal gate)  
6. Generate evidence-backed hypotheses  
7. Determine allowed action level  
8. Execute permitted runbook or request approval  
9. Verify recovery with health/metrics  
10. Postmortem / improvement proposals + audit trail  

Every remediation path: approval policy, timeout, max attempts, cooldown, circuit breaker, rollback/compensation, post-check, audit + trace ids, kill switch.

## API

| Method | Path | Notes |
|--------|------|--------|
| GET | `/api/v1/ops/runbooks` | Catalog |
| GET | `/api/v1/ops/incidents` | List |
| GET | `/api/v1/ops/incidents/{id}` | Detail |
| POST | `/api/v1/ops/incidents/{id}/cancel` | Stop workflow |
| POST | `/api/v1/ops/incidents/{id}/approve` | Human approval for L3/L4 / gated runbooks |
| GET/POST | `/api/v1/ops/kill-switch` | Emergency stop |
| GET | `/api/v1/ops/dead-letter` | DLQ (admin) |
| POST | `/api/v1/ops/simulate` | Acceptance sims (disable with `AIHUB_OPS_SIMULATIONS=0`) |
| POST | `/api/v1/ops/webhooks/{source}?hub_id=` | Public ingest (durable dedup) |

Webhook secret: `AIHUB_OPS_WEBHOOK_SECRET` (empty/`mock` accepts unsigned in lab).

## Simulations

`POST /api/v1/ops/simulate` or `simulate_scenario()`:

`transient_5xx`, `bad_deploy`, `db_unavailable`, `dependency_timeout`, `noisy_alert`, `duplicate_webhook`, `missing_telemetry`, `failed_rollback`.

Tests: `tests/test_ops_incidents.py`, `tests/test_ops_persistence.py`.

Live Sentry / Alertmanager / multi-process chaos: **NOT RUN**.
