# ADR-006: Сквозные policy ports

- **Статус:** Принято
- **Дата:** 2026-12-18

## Контекст

Авторизация, audit, лимиты стоимости и таймауты были размазаны (FastAPI deps, ad-hoc записи).

## Решение

Ввести `AuthzPort`, `AuditPort`, `CostLimitPort`, `TimeoutPort` в `ai_hub_core.ports` с null/SQL/role adapters. Доменный код принимает ports; entrypoints подключают adapters.

## Альтернативы

1. Оставить только FastAPI `Depends` как поверхность политики — отклонено для worker’ов.
2. Тяжёлый продукт policy engine — вне scope.

## Последствия

Authz grant MCP остаётся специализированным в `mcp_manager`; проверки ролей hub-wide используют `AuthzPort`.

## Влияние на безопасность

LLM не может быть реализацией AuthzPort; полномочия остаются в adapters.

## План миграции

Новые пути кода инжектят ports; legacy call sites мигрируют по возможности.

## Триггеры пересмотра

- Центральный движок OPA/Cedar
- Продуктовизация enforcement квот per-project