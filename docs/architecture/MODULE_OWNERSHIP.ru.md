# Владение модулями и публичные интерфейсы

Согласовано с `01_REPOSITORIES_AND_SUBSYSTEMS.md` и фасадами пакетов (`*/api.py`).

| Домен | Пакет | Публичный фасад | Владеет (данные) | Не должен владеть |
|-------|-------|-----------------|------------------|-------------------|
| Identity & Access | `ai_hub_core` | `ai_hub_core.api` | users, sessions/JWT, roles | состоянием диалога |
| Audit | `ai_hub_core` | `AuditPort` / `SqlAuditAdapter` | audit_logs | истиной статуса задач |
| Observability | `ai_hub_core.observability` | metrics/tracing helpers | только телеметрия | бизнес-решениями |
| Projects | `ai_hub_projects` | `ai_hub_projects.api` | projects | выполнением tools |
| Conversations | `ai_hub_channels` | `ai_hub_channels.api` | conversations, messages | внешними побочными эффектами |
| Agent Runtime | `ai_hub_agents` | `ai_hub_agents.api` | каталог агентов, хелперы политики native tools | учётными данными провайдеров |
| Model Gateway | `ai_hub_llm` | `ai_hub_llm.api` | usage_records, routing | authz проектов |
| Tools / Policy | `ai_hub_agents` + MCP grants | approvals + `McpManager.tool_allowed` | решения grant при invoke | бизнес-workflow |
| MCP | `ai_hub_mcp_manager` | `ai_hub_mcp_manager.api` | mcp_servers, grants, runtime | обходом tenant-wide auth |
| Skills | `ai_hub_skills` | `ai_hub_skills.api` | manifests / pins (files) | расширением прав |
| Tasks | `ai_hub_tasks` | `ai_hub_tasks.api` | tasks, outbox, inbox | непрозрачным состоянием только в памяти |
| Artifacts | `ai_hub_artifact_factory` | `ai_hub_artifact_factory.api` | файлы артефактов + QA-отчёты | транспортом чата |
| Integrations | `ai_hub_integrations` | `ai_hub_integrations.api` | состояние коннекторов | SoT core authz |
| Memory | `ai_hub_memory` | `ai_hub_memory.api` | memories, dialog summaries | хранением секретов |
| Ops | `ai_hub_ops` | package exports | incident schemas | заменой audit |

## Ports (сквозные)

Определены в `ai_hub_core.ports`:

- `AuthzPort` / `Principal` / `AuthzDecision`
- `AuditPort` / `AuditRecord`
- `CostLimitPort` / `CostDecision`
- `TimeoutPort` / `TimeoutBudget`

Адаптеры в `ai_hub_core.adapters`. Доменные пакеты зависят от портов, не от FastAPI.

## Направление зависимостей

```
apps/* (entrypoints) → package facades → (ports) ← adapters
                      ↘ domain peers only per ALLOWED_EDGES
```

Проверяется `scripts/check_architecture.py` и `tests/test_architecture_boundaries.py`.

## Запрещённые паттерны

1. Импорт внутренностей другого пакета (предпочитайте `*.api`).
2. SQL по таблицам, которыми вы не владеете (`architecture.data_ownership`).
3. Импорт FastAPI / ARQ / provider SDK в доменный пакет.
4. Циклы между доменными пакетами (напр. llm ↔ agents) — разрываются переносом tool markup в `ai_hub_core.tool_markup`.