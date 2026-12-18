# ADR-007: Семантика scope для MCP grant

- **Статус:** Принято (2026-12-18)
- **Контекст:** Prompt 02 / baseline R-01, R-02, R-15, R-16. `project_id` был в `mcp_grants`, но игнорировался; null role+user совпадал с любым вызывающим; не было revoke/expiry; фильтр каталога и invoke использовали пересекающиеся, но неполные проверки.
- **Решение:**
  1. **Tenant** = `hub_id` из аутентифицированной сессии / `McpManager(hub_id)` — никогда из аргументов tool.
  2. **Канонический контекст** `McpAuthzContext(hub_id, user_id, role, project_id?)` строится только из AuthContext + проверенных memberships (project разговора или явный проверенный project_id).
  3. **Subject:** новые grants требуют `role` и/или `user_id` (AND при обоих). Точное совпадение role (без наследования ролей). `role=service` разрешён для service identities.
  4. **Project:** `project_id IS NULL` → на уровне tenant. `project_id` задан → точное совпадение; отсутствующий project context → fail closed для этого grant (не эскалирует до tenant-wide).
  5. **Жизненный цикл:** мягкий revoke через `revoked_at`; опциональный `expires_at`. Исполнительный `authorize_tool` — источник истины; каталог использует ту же функцию; invoke повторно проверяет непосредственно перед side effect.
  6. **Повышенный риск MCP** (execute / external_send / production_change) требует `approved=True` или gate ожидания approval в chat.
  7. Ответы deny используют санитизированный `not_authorized` + `reason_code` + `decision_id` (без утечек существования между tenant).
- **Последствия:** Операторам при создании grant нужно передавать `role` или `user_id`. Project-scoped tools требуют контекста conversation/project. Legacy grants null/null остаются совпадаемыми до перезаписи (без расширения привилегий при миграции). STDIO sandbox отложен (Prompt 04).
- **Отвергнутые альтернативы:** Доверять project_id от модели; расширять null/null до authenticated-all как first-class API без явного флага; пропускать повторную проверку перед side effect.