# Runbook: повышенный уровень API 5xx

**Алерт:** `api_5xx_rate_high`  
**Симптомы:** Ошибки для пользователей; `status_class=5xx` на `/metrics`.

## Триаж

1. Открыть `GET /api/v1/observability/snapshot` — отметить `deployment_version`, недавние spans.
2. Взять `X-Trace-Id` / `X-Correlation-ID` неудачного запроса из логов или клиента.
3. Искать spans/логи по `trace_id` (API → enqueue → worker).
4. Проверить `/readyz` (БД) и heartbeat воркера (`aihub:worker:heartbeat`).
5. Если деплой в последний час: сравнить SHA связанного деплоя в `related_deploys` инцидента.

## Mitigate

- БД недоступна → восстановить Postgres; не перезапускать воркеры из-за кратковременных сбоев провайдера.
- Регрессия в коде → откат деплоя; открыть blameless postmortem.
- Downstream MCP/LLM → graceful degrade; см. runbook MCP / провайдера.

## Не делать

- Вставлять тела промптов или сырой вывод инструментов в тикеты/telemetry.