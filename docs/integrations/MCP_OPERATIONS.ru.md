# Эксплуатация MCP — lifecycle, pin SDK, retries

**Код:** `packages/mcp_manager/` (`runtime/`, `sdk_runtime.py`, `manager.py`)  
**См. также:** [MCP_AUTHORIZATION.md](../security/MCP_AUTHORIZATION.md), [MCP_STDIO_SANDBOX.md](../security/MCP_STDIO_SANDBOX.md), [MCP_SECURITY.ru.md](../security/MCP_SECURITY.ru.md), runbook [mcp-server-unhealthy.md](../operations/runbooks/mcp-server-unhealthy.md)

**Статус:** **beta** — `GET /api/v1/mcp/capabilities` → `ga_claim: false`. Нет MCP GA без E2E sandbox + reference servers в CI/staging.

Полная англ. версия (session pool, upgrade policy, reference servers): [MCP_OPERATIONS.md](MCP_OPERATIONS.md).

## Официальный SDK (не повышать версию вслепую)

| Item | Value |
|------|--------|
| Package | `mcp` (Python SDK) |
| **Pinned** | **`2.3.0`** (`mcp>=2.3.0,<2.4` в `ai-hub-mcp-manager`) |
| Released | 2026-10-02 |
| Используемые transports | Memory / STDIO / Streamable HTTP / SSE (только legacy compat) |
| HTTP stack | `httpx2` (required ≥2.10 для `max_sse_event_size`) |
| Session pool | owner-task per server; `session_reuse` default on |

### Заметки совместимости (v2.3.0)

- Используйте `streamable_http_client(url, http_client=…, max_sse_event_size=…)`. Kwarg v1 `streamablehttp_client` / `headers=` / `timeout=` **удалены**.
- Hub владеет `httpx2.AsyncClient` (pin-IP + no redirects через `secure_http`).
- Default размер SSE event — 1 MiB; Hub передаёт `tool_response_bytes` как `max_sse_event_size`.
- Client нужно использовать как `async with Client(...)` — одного construction недостаточно для connect.
- Migration: https://github.com/modelcontextprotocol/python-sdk/blob/v2.3.0/docs/migration.md

**Политика upgrade:** читать release notes + migration.md; гонять `tests/test_mcp_*.py`; обновить эту таблицу и pin перед merge.

## State machine lifecycle

```
disabled → connecting → ready
                      ↘ degraded (частичный сбой capability с warnings)
connecting → auth_failed | policy_denied | timeout | unhealthy
ready → connecting (reconnect / rediscover)
any → disabled (operator)
```

Поля API/UI: `status` / `lifecycle` / `diagnostics` на `GET /api/v1/mcp/servers`.

| State | Значение |
|-------|---------|
| `disabled` | Server `enabled=false` или config блокирует runtime |
| `connecting` | Connect / initialize / discover в процессе |
| `ready` | Discover успешен; tools в кэше |
| `degraded` | Tools перечислены, но resources/prompts упали (есть warnings) |
| `auth_failed` | Сбой authorization / credential |
| `policy_denied` | SSRF / sandbox / approval policy |
| `timeout` | Connect / list / invoke / overall deadline |
| `unhealthy` | Network / server / circuit open |

## Timeouts (config.timeouts)

| Key | Default | Назначение |
|-----|---------|---------|
| `connect` | 10s | Бюджет TCP/TLS / spawn процесса (HTTP client) |
| `initialize` | 15s | Protocol initialize (внутри client context) |
| `list_tools` | 20s | Каждая страница `tools/list` |
| `invoke` | 60s (или legacy `timeout`) | Один `tools/call` |
| `read` | = invoke | Stream read |
| `overall` | max(120, invoke+30) | Wall deadline для discover/invoke session |

## Cancellation

Передайте `config["_cancel_token"]` (`CancelToken`) или callable `_abort_check`. Проверяется перед connect и перед/во время invoke. STDIO cleanup в `finally` (sandbox workspace + process tree).

## Retries и circuit breaker

| Operation | Retries | Notes |
|-----------|---------|-------|
| Remote discover/connect | До 3, exponential + full jitter | Idempotent |
| Tool invoke | **None** по умолчанию | Non-idempotent |
| Tool invoke + `idempotentHint` / `idempotent_tools` | До 2 | Только явный контракт |
| Circuit open | Fail fast `mcp_circuit_open` | 5 failures → 30s open |

## Discovery cache

- TTL по умолчанию 300s (`discovery_ttl_seconds`).
- Инвалидация при update config, create/revoke grant (bump grant epoch).
- Stale tools сохраняются для diagnostics с `_discovery_stale=true` — при сбое **не** молча очищаются.

## Tool namespace и budget

- Все MCP tools экспонируются только как `mcp.<server>.<tool>`.
- Коллизия с native names отклоняется (`filter_colliding_specs`).
- Лимит каталога + schema token budget → прозрачная meta `catalog_degraded` (никогда silent drop всего каталога без status).

## Таксономия ошибок

Категории: `configuration`, `authorization`, `policy`, `network`, `protocol`, `server`, `timeout`, `cancelled`, `resource`, `internal`.  
Каждый `McpRuntimeError` несёт `correlation_id` + `user_status` для API/UI.

## Graceful shutdown / rolling deploy

- Session pool owner tasks закрываются на invalidate/shutdown; STDIO cleanup в `finally` owner task.
- Rolling API/worker: in-flight может вернуть `mcp_cancelled` / reset; не авто-retry non-idempotent tools.
- Orphan STDIO containers: см. STDIO sandbox runbook (`aihub-mcp-*`).