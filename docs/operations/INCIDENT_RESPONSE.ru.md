# Реагирование на инциденты

## Принципы

- Предпочитать: доказательства → диагноз → **согласование** → действие → проверка.
- Без неограниченного автоматического remediation в production.
- Исправления в коде — через ветку + тесты + PR (не hot-patch на prod без ревью).

## Жизненный цикл

Обнаружение → дедупликация → классификация → доказательства → гипотеза → план → согласование → выполнение → повторная проверка → закрытие → postmortem.

Устойчивое состояние: таблицы `ops_incidents` / telemetry (см. `packages/ops`). После рестарта нельзя «придумать» зелёный статус.

## Точки входа

| Сигнал | Первый документ |
|--------|-----------|
| API 5xx | [runbooks/api-5xx.ru.md](runbooks/api-5xx.ru.md) |
| Зависшие задачи | [runbooks/stuck-jobs.ru.md](runbooks/stuck-jobs.ru.md) |
| MCP | [runbooks/mcp-server-unhealthy.ru.md](runbooks/mcp-server-unhealthy.ru.md) |
| Подозрение на потерю данных | [DISASTER_RECOVERY.ru.md](DISASTER_RECOVERY.ru.md) |

Корреляция: распространять `trace_id` / `correlation_id` из middleware observability; никогда не логировать секреты или тела исходников.