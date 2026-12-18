# Runbook — MCP server unhealthy

**Симптомы:** `diagnostics.status` в `{unhealthy, timeout, auth_failed, connecting}` застрял; в чате MCP catalog unavailable с `correlation_id`; invoke с ошибками `mcp_circuit_open` / `connect_failed` / `mcp_timeout`.

## Триаж (5 минут)

1. **Прочитать diagnostics** — `GET /api/v1/mcp/servers` → `diagnostics.correlation_id`, `error`, `category`, `discovery_stale`.
2. **Логи** — искать в логах API/worker `correlation_id` / `mcp_discover_failed` / `mcp_catalog_load_failed`.
3. **Классифицировать по category:**
   - `configuration` — исправить URL/command/image pin/`enabled_runtime`.
   - `authorization` / `auth_failed` — token/`env_ref` / grants.
   - `policy` / `policy_denied` — allowlist SSRF / approval / sandbox.
   - `network` / `timeout` — DNS, firewall, удалённый MCP доступен, circuit open.
   - `protocol` — диалект сервера / oversized SSE / некорректный JSON.
   - `server` — падение удалённого процесса.

## Mitigations

| Действие | Как |
|--------|-----|
| Снять трафик | `PATCH` server `enabled=false` |
| Сбросить circuit | Перезапуск процесса API (process-local breaker) или ждать `open_seconds` (~30s) |
| Принудительный rediscover | `POST …/discover` (путь `force` при stale) после исправления |
| STDIO-сироты | `docker ps -a --filter name=aihub-mcp-` затем `docker rm -f` |
| Секреты | Ротировать brokered `env_ref`, если утекли в логи (должны быть редактированы) |

## Проверить восстановление

1. Discover возвращает `ok=true`, `lifecycle=ready` (или `degraded` только с явными предупреждениями).
2. Каталог перечисляет ожидаемые инструменты `mcp.*` для пользователя с grant.
3. Идемпотентный тестовый invoke успешен; неидемпотентные инструменты требуют approval по конфигу.
4. Ход чата больше не дописывает «MCP catalog unavailable».

## Эскалация

Если `category=protocol` после обновления SDK-совместимого сервера: проверить pin в [MCP_OPERATIONS.md](../../integrations/MCP_OPERATIONS.md) (`mcp==2.3.0`) перед bump SDK.