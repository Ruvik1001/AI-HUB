# MCP operations — lifecycle, SDK pin, retries

**Code:** `packages/mcp_manager/` (`runtime/`, `sdk_runtime.py`, `manager.py`)  
**Related:** [MCP_AUTHORIZATION.md](../security/MCP_AUTHORIZATION.md), [MCP_STDIO_SANDBOX.md](../security/MCP_STDIO_SANDBOX.md), [MCP_SECURITY.md](../security/MCP_SECURITY.md), runbook [mcp-server-unhealthy.md](../operations/runbooks/mcp-server-unhealthy.md)

**Status:** **beta** — `GET /api/v1/mcp/capabilities` reports `ga_claim: false`. No MCP GA until sandbox + reference-server E2E PASS in CI/staging.

## Official SDK (do not bump blindly)

| Item | Value |
|------|--------|
| Package | `mcp` (Python SDK) |
| **Pinned** | **`2.3.0`** (`mcp>=2.3.0,<2.4` in `ai-hub-mcp-manager`) |
| Constant | `ai_hub_mcp_manager.sdk_runtime.MCP_SDK_VERSION` |
| Released | 2026-10-02 |
| Transports used | Memory fixture / STDIO / Streamable HTTP / SSE (legacy compat only) |
| HTTP stack | `httpx2` (required ≥2.10 for `max_sse_event_size`) |

### Compatibility notes (v2.3.0)

- Use `streamable_http_client(url, http_client=…, max_sse_event_size=…)`. The v1 `streamablehttp_client` / `headers=` / `timeout=` kwargs are **removed**.
- Hub owns the `httpx2.AsyncClient` (pin-IP + no redirects via `secure_http`).
- Default SSE event size is 1 MiB; Hub passes `tool_response_bytes` as `max_sse_event_size`.
- Client must be used as `async with Client(...)` — construction alone does not connect.
- Modern protocol **removed** `ping` (2026-07-28); Hub does not require ping for session reuse.
- Migration: https://github.com/modelcontextprotocol/python-sdk/blob/v2.3.0/docs/migration.md

### Upgrade policy

1. Read SDK release notes + `migration.md` for the target tag.
2. Bump pin in `packages/mcp_manager/pyproject.toml` and `MCP_SDK_VERSION`.
3. Run `tests/test_mcp_*.py` (incl. session pool + Streamable HTTP reference server).
4. Update this table, [MCP_SECURITY.md](../security/MCP_SECURITY.md), and capability report.
5. Do **not** claim MCP GA from a pin bump alone.

## Transports

| Transport | Production | Session reuse | Notes |
|-----------|------------|---------------|-------|
| `stdio` | Container/Podman sandbox required | Yes (owner task) | Fail closed if runtime missing |
| `http` / `streamable_http` | SSRF + egress allowlist | Yes | Preferred remote path |
| `sse` | Same HTTP security | **No** (one-shot) | Legacy compat only |
| `memory` | Tests/fixtures | Yes | Not a customer remote transport |

Pipeline: **discover → schema validate → tool registry → model schema → policy → execute → normalize**.

Resources/prompts may appear on discover for diagnostics; **no product invoke/read API** without a dedicated authorization model.

## Session lifecycle

```
initialize → capabilities → (optional legacy ping) → ready
ready → invoke / rediscover
idle TTL / fingerprint change / disable / delete → shutdown → cleanup
```

- Process-local **session pool** (`runtime/session_pool.py`): one owner asyncio Task per server key so MCP/anyio cancel scopes stay single-task.
- Default reuse on; set `session_reuse: false` or `_force_new_session` for one-shot.
- Idle TTL: `session_idle_seconds` (default 300s).
- Invalidate on server delete / disable / config change.
- STDIO sandbox cleanup runs when the owner task exits — not after every tool call.

## Lifecycle state machine

```
disabled → connecting → ready
                      ↘ degraded (partial capability failure with warnings)
connecting → auth_failed | policy_denied | timeout | unhealthy
ready → connecting (reconnect / rediscover)
any → disabled (operator)
```

API/UI: `status` / `lifecycle` / `diagnostics` / `transport_features` / `sdk_version` on `GET /api/v1/mcp/servers`.  
Platform facts: `GET /api/v1/mcp/capabilities` and `GET /api/v1/product/capabilities` → `mcp`.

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

Pass `config["_cancel_token"]` (`CancelToken`) or `_abort_check` callable. Checked before connect and before/during invoke. Pool invalidate + STDIO cleanup on cancel/shutdown.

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
- Cached tool lists are **never** authorization.

## Tool namespace & budget

- All MCP tools exposed as `mcp.<server>.<tool>` only.
- Collision with native names rejected (`filter_colliding_specs`).
- Catalog limit + schema token budget → transparent `catalog_degraded` meta.

## Reference servers (CI / staging)

| Kind | How |
|------|-----|
| Memory | `transport=memory`, fixture `echo` |
| STDIO | `python -m ai_hub_mcp_manager.reference_servers` (trusted_local lab only) |
| Streamable HTTP | `echo_http_app()` + uvicorn; require egress allowlist for `127.0.0.1` |

## Error taxonomy

Categories: `configuration`, `authorization`, `policy`, `network`, `protocol`, `server`, `timeout`, `cancelled`, `resource`, `internal`.  
Every `McpRuntimeError` carries `correlation_id` + `user_status` for API/UI.

## Graceful shutdown / rolling deploy

- Session pool owner tasks exit on invalidate/shutdown; STDIO workspace/containers cleaned in owner `finally`.
- Rolling API/worker: in-flight invokes may return `mcp_cancelled` / connection reset; clients must not auto-retry non-idempotent tools.
- Orphan STDIO containers: see STDIO sandbox runbook (`aihub-mcp-*`).
- Pool metrics: `get_session_pool().metrics_snapshot()`.
