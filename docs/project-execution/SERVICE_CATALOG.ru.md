# Каталог сервисов — промпт 02

**Русский** | [English](SERVICE_CATALOG.md)

Один Git monorepo, несколько независимо исполняемых процессов. Статусы: `VERIFIED`, `IMPLEMENTED_NOT_VERIFIED`, `PARTIAL`, `BLOCKED`, `NOT_IMPLEMENTED`.

Зелёный HEAD промпта 02: `a0e82a4` (feature `5804f58`). После каждого push обновляйте PROGRESS.ru.md.

## Единицы развёртывания

| Единица | Путь / target | Зачем процесс | Health | Статус |
|---------|---------------|---------------|--------|--------|
| API | `apps/api` · `api` | control plane | `/livez` `/readyz` | PARTIAL |
| MCP Gateway | `apps/mcp-gateway` · `mcp-gateway` | изоляция STDIO/HTTP MCP | `/livez` `/readyz` | VERIFIED (код+compose); live kill drill локально может быть NOT RUN |
| Worker | `apps/worker` | durable jobs | Redis + HTTP `:8081` | PARTIAL |
| Bot / Web / Migrate / Local Runtime | существующие | как раньше | см. EN | PARTIAL / VERIFIED (migrate CI) |

Memory, Notifications, Ops, Agent Runtime **не** выделены в отдельные процессы без драйвера изоляции.

## Правила

- Apps не импортируют apps-соседей.
- Packages — матрица `ALLOWED_EDGES`.
- Межпроцессное общение: HTTP или Postgres tasks/outbox.

## MCP

`AIHUB_MCP_EXECUTION=inline|remote`. Prod Compose → `remote`. Недоступный gateway → ошибка tool, API жив.

## Jobs

Inbox на execute path при `idempotency_key`, heartbeat loop, fail-closed пакеты ролей, optional worker HTTP health — в коде.

## Link codes

Redis + memory fallback.

## Запуск

```bash
docker compose -f deploy/docker/docker-compose.yml up -d postgres redis api
docker compose -f deploy/docker/docker-compose.yml --profile full up -d
AIHUB_MCP_EXECUTION=remote docker compose -f deploy/docker/docker-compose.yml --profile mcp up -d
```

Capacity не заявляется без нагрузочного теста.
