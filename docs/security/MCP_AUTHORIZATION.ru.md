# Модель авторизации MCP

**ADR:** [ADR-007](../engineering/ADR/007-mcp-grant-scopes.md)  
**Code:** `packages/mcp_manager/authz.py`, `manager.py` · API `apps/api/.../routers/mcp.py`

## Таблица наследования scope

| Поля grant | Имя scope | Совпадение когда |
|--------------|------------|--------------|
| `hub_id` (всегда) | Tenant | Hub manager/session равен hub grant (жёсткая граница) |
| `project_id IS NULL` | Tenant-wide | Любой project context (включая отсутствие) |
| `project_id = P` | Project-scoped | Только `ctx.project_id == P`; **отсутствующий ctx.project_id → deny** (без escalation) |
| `user_id = U` | User-scoped | `ctx.user_id == U` |
| `role = R` | Role / service | Точное `ctx.role == R` (`service` для service identity) |
| `user_id` + `role` | Combined | **AND** — оба совпадают |
| `revoked_at` задан | — | Никогда |
| `expires_at <= now` | — | Никогда |

**Без наследования:** Project grant ≠ tenant-wide. Grant tenant A ≠ tenant B. Role `member` ≠ `owner`. User A ≠ user B.

**Новые grants** должны задавать `role` и/или `user_id` (иначе `mcp_grant_invalid_subject`).

## Поток решения

```mermaid
flowchart TD
  req[Вызов или фильтр каталога] --> ctx[Собрать McpAuthzContext из AuthContext]
  ctx --> hub{hub_id совпадает + server в hub?}
  hub -->|no| deny1[deny server_not_found / hub_mismatch]
  hub -->|yes| en{server enabled?}
  en -->|no| deny2[deny server_disabled]
  en -->|yes| grants[Загрузить mcp_grants для hub+server]
  grants --> match[Фильтр: active subject project tool allow/deny]
  match -->|none| deny3[deny grant_missing / mismatch / expired / revoked]
  match -->|deny list hit| deny4[deny tool_denied]
  match -->|allow| elev{Повышенный риск?}
  elev -->|yes and not approved| deny5[deny approval_required]
  elev -->|ok| recheck[Повторная авторизация непосредственно перед side effect]
  recheck -->|fail| deny6[deny pre_side_effect]
  recheck -->|ok| strip[strip_scope_spoof_keys для arguments]
  strip --> call[call_tool_async / return ToolSpec]
```

## Call sites

| Действие | Entry |
|--------|--------|
| Create grant | `POST /api/v1/mcp/grants` → `McpManager.set_grant` |
| List grants | `GET /api/v1/mcp/grants` |
| Revoke | `DELETE /api/v1/mcp/grants/{id}` → soft `revoked_at` |
| Catalog / chat discovery filter | `tool_specs_for_user(ctx)` → `authorize_tool` |
| Execute | `invoke` / `invoke_namespaced` → authorize → approval → **re-authorize** → strip args → SDK call |
| Chat | `services/chat.py` собирает ctx из `AuthContext` + `conv.project_id` |

## Reason codes (audit / diagnostics)

| Code | Значение |
|------|---------|
| `mcp_granted` | Allow |
| `mcp_grant_missing` | Нет matching allow |
| `mcp_grant_expired` | `expires_at` прошло |
| `mcp_grant_revoked` | Soft-revoked |
| `mcp_project_mismatch` / `mcp_project_context_required` | Project scope |
| `mcp_user_mismatch` / `mcp_role_mismatch` | Subject |
| `mcp_tool_denied` | Deny list |
| `mcp_viewer_denied` | Viewer не может invoke MCP |
| `mcp_approval_required` | Повышенный риск без approval |
| `mcp_server_not_found` / `mcp_server_disabled` | Server |
| `mcp_grant_invalid_subject` | Валидация при create |

Public HTTP deny body: `{ "error": "not_authorized", "reason_code", "decision_id" }` — без secrets, без подсказок о существовании cross-tenant resource.

## Гонка: revoke vs in-flight invoke

Авторизация **не** замораживается при discovery. Решение принимается на входе invoke и **снова непосредственно перед** `call_tool_async`. Grant, отозванный после catalog load / после первой проверки, но до side effect, fail closed на второй проверке.

Долгие MCP calls, уже прошедшие вторую проверку, не прерываются mid-transport (см. Prompt 05 про cancellation); новые calls deny.

## Migration

Alembic `0006_mcp_grant_lifecycle`: additive `expires_at`, `revoked_at`, `created_at` (Postgres). Без расширения привилегий. См. migration docstring про expand/contract / rollback notes.