# MCP operations — lifecycle, SDK pin, retries

**Code:** `packages/mcp_manager/` (`runtime/`, `sdk_runtime.py`, `manager.py`)  
**Related:** [MCP_AUTHORIZATION.md](../security/MCP_AUTHORIZATION.md), [MCP_STDIO_SANDBOX.md](../security/MCP_STDIO_SANDBOX.md), runbook [mcp-server-unhealthy.md](../operations/runbooks/mcp-server-unhealthy.md)

## Official SDK (do not bump blindly)

| Item | Value |
|------|--------|
| Package | `mcp` (Python SDK) |
| **Pinned** | **`2.3.0`** (`mcp>=2.3.0,<2.4` in `ai-hub-mcp-manager`) |
| Released | 2026-10-02 |
| Transports used | In-process / STDIO (`StdioServerParameters`) / Streamable HTTP (`streamable_http_client`) / SSE (`sse_client`) |
| HTTP stack | `httpx2` (required ≥2.10 for `max_sse_event_size`) |

### Compatibility notes (v2.3.0)

- Use `streamable_http_client(url, http_client=…, max_sse_event_size=…)`. The v1 `streamablehttp_client` / `headers=` / `timeout=` kwargs are **removed**.
- Hub owns the `httpx2.AsyncClient` (pin-IP + no redirects via `secure_http`).
- Default SSE event size is 1 MiB; Hub passes `tool_response_bytes` as `max_sse_event_size`.
- Client must be used as `async with Client(...)` — construction alone does not connect.
- Migration: https://github.com/modelcontextprotocol/python-sdk/blob/v2.3.0/docs/migration.md

**Upgrade policy:** read release notes + migration.md; run `tests/test_mcp_*.py`; update this table and pin before merging.

## Lifecycle state machine

```
disabled → connecting → ready
                      ↘ degraded (partial capability failure with warnings)
connecting → auth_failed | policy_denied | timeout | unhealthy
ready → connecting (reconnect / rediscover)
any → disabled (operator)
```

API/UI fields: `status` / `lifecycle` / `diagnostics` on `GET /api/v1/mcp/servers`.

| State | Meaning |
|-------|---------|
| `disabled` | Server `enabled=false` or config blocks runtime |
| `connecting` | Connect / initialize / discover in progress |
| `ready` | Discover succeeded; tools cached |
| `degraded` | Tools listed but resources/prompts failed (warnings present) |
| `auth_failed` | Authorization / credential failure |
| `policy_denied` | SSRF / sandbox / approval policy |
| `timeout` | Connect / list / invoke / overall deadline |
| `unhealthy` | Network / server / circuit open |

## Timeouts (config.timeouts)

| Key | Default | Purpose |
|-----|---------|---------|
| `connect` | 10s | TCP/TLS / process spawn budget (HTTP client) |
| `initialize` | 15s | Protocol initialize (within client context) |
| `list_tools` | 20s | Each `tools/list` page |
| `invoke` | 60s (or legacy `timeout`) | Single `tools/call` |
| `read` | = invoke | Stream read |
| `overall` | max(120, invoke+30) | Wall deadline for discover/invoke session |

## Cancellation

Pass `config["_cancel_token"]` (`CancelToken`) or `_abort_check` callable. Checked before connect and before/during invoke. STDIO cleanup runs in `finally` (sandbox workspace + process tree).

## Retries & circuit breaker

| Operation | Retries | Notes |
|-----------|---------|-------|
| Remote discover/connect | Up to 3, exponential + full jitter | Idempotent |
| Tool invoke | **None** by default | Non-idempotent |
| Tool invoke + `idempotentHint` / `idempotent_tools` | Up to 2 | Explicit contract only |
| Circuit open | Fail fast `mcp_circuit_open` | 5 failures → 30s open |

## Discovery cache

- TTL default 300s (`discovery_ttl_seconds`).
- Invalidated on config update, grant create/revoke (grant epoch bump).
- Stale tools kept for diagnostics with `_discovery_stale=true` — **not** silently cleared on failure.

## Tool namespace & budget

- All MCP tools exposed as `mcp.<server>.<tool>` only.
- Collision with native names rejected (`filter_colliding_specs`).
- Catalog limit + schema token budget → transparent `catalog_degraded` meta (never silent drop of entire catalog without status).

## Error taxonomy

Categories: `configuration`, `authorization`, `policy`, `network`, `protocol`, `server`, `timeout`, `cancelled`, `resource`, `internal`.  
Every `McpRuntimeError` carries `correlation_id` + `user_status` for API/UI.

## Graceful shutdown / rolling deploy

- Per-call Client context managers — no long-lived session pool yet; shutdown cancels in-flight awaits; STDIO `finally` cleans workspace/containers.
- Rolling API/worker: in-flight invokes may return `mcp_cancelled` / connection reset; clients should not auto-retry non-idempotent tools.
- Orphan STDIO containers: see STDIO sandbox runbook (`aihub-mcp-*`).
