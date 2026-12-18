# Runbook: API 5xx elevated

**Alert:** `api_5xx_rate_high`  
**Symptoms:** User-facing failures; `status_class=5xx` on `/metrics`.

## Triage

1. Open `GET /api/v1/observability/snapshot` — note `deployment_version`, recent spans.
2. Pick a failing request `X-Trace-Id` / `X-Correlation-ID` from logs or client.
3. Search spans/logs by `trace_id` (API → enqueue → worker).
4. Check `/readyz` (DB) and worker heartbeat (`aihub:worker:heartbeat`).
5. If deploy within last hour: compare related deploy SHA in incident `related_deploys`.

## Mitigate

- DB down → restore Postgres; do not restart workers for provider blips.
- Code regression → rollback deploy; open blameless postmortem.
- Downstream MCP/LLM → degrade gracefully; see MCP / provider runbooks.

## Do not

- Paste prompt bodies or tool raw output into tickets/telemetry.
