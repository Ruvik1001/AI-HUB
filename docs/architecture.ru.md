# Архитектура

AI Hub Factory — **модульный монолит**: один Compose-стек на инстанс хаба, Python-пакеты по доменам, отдельные процессы только где нужно (API, worker, bot, web; опциональный OpenAI-compatible gateway).

Полная EN-версия с диаграммами: [architecture.md](architecture.md). Честная матрица: [features.ru.md](features.ru.md).

## Изоляция

| Уровень | Механизм |
|---|---|
| Инстанс хаба | Отдельный Compose-проект, volumes, `.env`, порты |
| Пользователи Shared | `hub_id` + user; фильтры / **частичный** Postgres RLS |
| Dedicated | `HUB_MODE=dedicated`, один owner |
| Секреты | `instances/<id>/secrets.env` — не в Git |
| Локальный код | На машине пользователя; Hub получает только минимальный контекст |

## Пакеты (кратко)

`core`, `llm` (ModelRouter), `memory`, `mcp_manager` (**beta** в chat при grant), `skills` / `agents`, `artifact_factory`, `integrations`, `ops`, `projects` / `tasks`, `channels`, `privacy`, `voice`.

**Не заявляем:** pgvector в текущих миграциях; MCP GA; multi-tenant SaaS.

См. также: [request-flow.ru.md](request-flow.ru.md), [deploy.ru.md](deploy.ru.md), [security.ru.md](security.ru.md).
