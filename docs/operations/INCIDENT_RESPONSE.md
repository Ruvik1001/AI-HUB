# Incident response

## Principles

- Prefer evidence → diagnosis → **approval** → action → verify.
- No unbounded production auto-remediation.
- Code fixes go through branch + tests + PR (not hot-patch on prod without review).

## Lifecycle

Detect → dedupe → classify → evidence → hypothesis → plan → approval → execute → re-check → close → postmortem.

Durable state: `ops_incidents` / telemetry tables (see `packages/ops`). Restart must not invent a green status.

## Entry points

| Signal | First doc |
|--------|-----------|
| API 5xx | [runbooks/api-5xx.md](runbooks/api-5xx.md) |
| Stuck jobs | [runbooks/stuck-jobs.md](runbooks/stuck-jobs.md) |
| MCP | [runbooks/mcp-server-unhealthy.md](runbooks/mcp-server-unhealthy.md) |
| Data loss suspicion | [DISASTER_RECOVERY.md](DISASTER_RECOVERY.md) |

Correlation: propagate `trace_id` / `correlation_id` from observability middleware; never log secrets or source bodies.
