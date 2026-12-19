# Карта репозиториев — промпт 01

**Русский** | [English](REPOSITORY_MAP.md)

Проверенные SHA: AI-HUB `37fd50f38e98b45c66c237556fa716f50d70524e`, AI-HUB-IDE `d760f6f6b1e76a6f369519453417dde1d5849976`.

## 1. Фактическое дерево AI-HUB

Модульный монолит. Каталога `services/` **нет**.

```text
apps/api              FastAPI :8000
apps/worker           ARQ worker (роли AIHUB_WORKER_ROLE)
apps/bot              Telegram (HTTP-клиент API, без БД)
apps/web              Next.js :3000
apps/vscode-extension Factory extension ai-hub-factory 0.5.1
apps/local-bridge     CLI рабочей станции, PROTOCOL_VERSION=1
apps/local-runtime    процесс рабочей станции, loopback :8741
packages/core         config, DB, Alembic 0001–0010, RLS
packages/tasks        durable jobs, lease, outbox, inbox helpers
packages/llm, memory, agents, mcp_manager, skills, artifact_factory,
packages/integrations, ops, projects, channels, privacy, voice
deploy/docker         Compose + Dockerfiles
```

Языки: Python 3.11+ (CI/Docker 3.12), TypeScript/JavaScript. Менеджер: uv. Лицензия: MIT.

## 2. Развёртываемые единицы

| Единица | Где исполняется | Health | Падение | Данные | Масштаб | Тесты |
|---------|-----------------|--------|---------|--------|---------|-------|
| API | Hub Compose | `/livez` `/readyz` `/health` `/metrics` | чат, auth, MCP, artifacts | таблицы `public` | лимиты prod compose; multi-replica не доказан | pytest + CI |
| Worker | Hub Compose | Redis heartbeat; **нет HTTP** | задачи стоят; `/readyz` API всё ещё 200 при живой БД | `tasks` | роли в scale compose | job tests |
| Artifact image | worker + LibreOffice | как worker | visual QA | файлы; таблицы artifacts в models нет | 4G в scale | LibreOffice skip без установки |
| Bot / Web / Migrate | Hub | process / Next / exit | свой контур | bot/web без своей БД | single | bot E2E и Playwright не в CI |
| MCP STDIO | sidecar из API | зависит | зависший tool может блокировать chat | MCP tables | ограничено | часть тестов skip |
| Local Runtime | ПК пользователя | `/health` `/ready` | только local inference | `~/.aihub/local-runtime` | на машину | local-ai CI |
| Factory extension | VS Code | n/a | клиент редактора | SecretStorage | n/a | Hub CI |

В production profile `/readyz` требует БД + Redis + worker heartbeat (G-P1-05). Dev — только БД. `/livez` без зависимостей. Soft: `AIHUB_READYZ_SOFT_REDIS` / `AIHUB_READYZ_SOFT_WORKER`.

## 3. Связность request path

В процессе API исполняются: MCP (`McpManager`, singleton pool), document tools, integrations HTTP, coding sandbox по умолчанию, device gateway registry в памяти.

Worker image ставит только пакет `ai-hub-worker` без `ai-hub-integrations` в `pyproject.toml`. Импорт handlers обёрнут в `try/except`. В `HANDLERS` нет `artifact.*` / `mcp.*`. `extract_memory` возвращает `unimplemented`.

## 4. Данные, Redis, durable execution

Подтверждённые задачи Hub хранятся в Postgres. Redis — доставка ARQ, не единственное хранилище.

Lease, create-idempotency, DLQ, outbox, fencing, recovery — есть. Heartbeat вызывается один раз до `execute_claimed`. Inbox helpers не вызываются из execute path.

In-memory: `LINK_CODES`, device gateway, MCP pool, метрики.

`login`/`register`/`refresh` используют `get_db_hub_scoped` (промпт 03a). Prod API — `aihub_app`. Доказательство: `tests/test_auth_rls_postgres.py` в CI.

## 5. Observability, backup, containers

Метрики API в процессе. Worker без `/metrics`. Collector в compose нет. Prod: non-root, cap_drop. CI restore drill на disposable DB прошёл; git evidence всё ещё NOT RUN.

## 6. AI-HUB-IDE

Overlay, не vendored fork. Pin Code-OSS `1.151.0`. `desktop_installers.claimed` пуст. Overlay ≠ desktop installer. Extension `0.5.4` с Local AI client без lifecycle Runtime. Open VSX не опубликован. `updateUrl` пустой.

## 7. Целевая форма monorepo

Один Git repo. Не создавать пустые `services/`. Вынести MCP/sandbox/artifacts из API process. Worker image должен ставить пакеты handlers. Контракты — versioned API/queue. Миграции остаются в `packages/core/alembic`.

## 8. Дрейф документации

`KNOWN_LIMITATIONS.md` всё ещё пишет RLS fail-open. Restore evidence в git — NOT RUN при PASS в CI. IDE commercial report цитирует старый HEAD.

Канонические execution-документы программы лежат в `docs/project-execution/` этого репозитория и покрывают оба remote.
