# Runbook — MCP server unhealthy

**Symptoms:** `diagnostics.status` in `{unhealthy, timeout, auth_failed, connecting}` stuck; chat shows MCP catalog unavailable with `correlation_id`; invoke errors with `mcp_circuit_open` / `connect_failed` / `mcp_timeout`.

## Triage (5 minutes)

1. **Read diagnostics** — `GET /api/v1/mcp/servers` → `diagnostics.correlation_id`, `error`, `category`, `discovery_stale`.
2. **Logs** — search API/worker logs for `correlation_id` / `mcp_discover_failed` / `mcp_catalog_load_failed`.
3. **Classify by category:**
   - `configuration` — fix URL/command/image pin/`enabled_runtime`.
   - `authorization` / `auth_failed` — token/`env_ref` / grants.
   - `policy` / `policy_denied` — SSRF allowlist / approval / sandbox.
   - `network` / `timeout` — DNS, firewall, remote MCP up, circuit open.
   - `protocol` — server dialect / oversized SSE / malformed JSON.
   - `server` — remote process crash.

## Mitigations

| Action | How |
|--------|-----|
| Drain traffic | `PATCH` server `enabled=false` |
| Clear circuit | Restart API process (process-local breaker) or wait `open_seconds` (~30s) |
| Force rediscover | `POST …/discover` (uses `force` path when stale) after fix |
| STDIO orphans | `docker ps -a --filter name=aihub-mcp-` then `docker rm -f` |
| Secrets | Rotate brokered `env_ref` credentials if leaked in logs (should be redacted) |

## Verify recovery

1. Discover returns `ok=true`, `lifecycle=ready` (or `degraded` with explicit warnings only).
2. Catalog lists expected `mcp.*` tools for a granted user.
3. Idempotent test tool invoke succeeds; non-idempotent tools require approval as configured.
4. Chat turn no longer appends “MCP catalog unavailable”.

## Escalate

If `category=protocol` after SDK-compatible server upgrade: check [MCP_OPERATIONS.md](../../integrations/MCP_OPERATIONS.md) pin (`mcp==2.3.0`) before bumping SDK.
