# Архитектура — текущее состояние (базовая линия)

**Дата:** 2026-12-18  
**Git:** `main` @ `597af17c2f770d5a5e6118ca19d9fae1b0b59de5` (clean)  
**Source of truth для этого снимка:** код + команды в [../audit/BASELINE_2026-12-18.md](../audit/BASELINE_2026-12-18.md).  
Предыдущий `docs/engineering/CURRENT_STATE.md` — связанная инвентаризация; этот файл — архитектурная базовая линия после повторной верификации.

---

## 1. Форма

**Модульный монолит** (uv workspace): один deployable API + worker + bot, общие пакеты, опциональные клиенты web/extension. Выделение микросервисов **не** следует из текущих ADR только из-за размера.

**Границы (Prompt 10):** фасады `api.py` пакетов, `ai_hub_core.ports` / adapters, матрица импортов (`scripts/check_architecture.py`), роли worker через `AIHUB_WORKER_ROLE`, C4 + ADR в `docs/architecture/`.

```
apps/api          FastAPI — основной control plane
apps/worker       ARQ — durable tasks / recovery cron
apps/bot          Telegram (aiogram)
apps/web          Next.js 14 UI
apps/vscode-extension  Continuum chat + PC bridge
apps/local-bridge      Local privacy/path helpers CLI
packages/*        Доменные библиотеки (core, llm, mcp_manager, …)
deploy/           Compose, scripts, ansible
```

**Плоскость данных:** PostgreSQL (prod) · Redis/ARQ · файловое хранилище hub · per-instance `hub.yaml`/`secrets.env`.

---

## 2. Модель доверия и мультитенантности

| Слой | Механизм | Проверено? |
|------|----------|------------|
| Auth | JWT access/refresh, bcrypt, jti revoke | Да — код + тесты |
| Привязка к hub | `hub_id` в токене должен совпадать с `Settings.hub_id` | Да |
| Фильтры приложения | Сервисы принимают `hub_id` (+ user_id) | Да — `test_tenancy_leak` |
| Postgres RLS | GUC `app.hub_id` + политики на tenant-таблицах | Частично — **fail-open при NULL GUC**; worker не задаёт |
| Scope проекта | Пакет Projects есть; MCP grants **не** enforce `project_id` | Разрыв ПОДТВЕРЖДЁН |

**Правило полномочий (продукт):** вывод LLM никогда не выдаёт tools. Policy engine + повторная проверка MCP `tool_allowed` перед invoke.

---

## 3. Топология запросов

См. [../audit/EXECUTION_PATHS.md](../audit/EXECUTION_PATHS.md) для цепочек символов.

Высокий уровень:

1. Все каналы → `POST /api/v1/chat` continuum.
2. Быстрый путь vs оркестрируемые фазы (`should_orchestrate` / `phase_plan`).
3. Tools: allowlist native Hub + динамические `mcp.<server>.<tool>` при наличии grant.
4. Multitask может поставить в ARQ `run_task` с durable строками Task.

---

## 4. Подсистема MCP

| Возможность | Состояние |
|-------------|-----------|
| SDK | Официальный клиент `mcp` 2.x |
| Транспорты | memory/fixture, STDIO (allowlist + **sandbox** + `enabled_runtime`), Streamable HTTP, SSE |
| Кэш discovery | `server.config["_discovered_tools"]` (+ поля Alembic 0003) |
| AuthZ | Hub grants allow/deny; deny побеждает; scope проекта + мягкий revoke (Prompt 02) |
| Сеть | Общая исходящая политика + pin-IP; у MCP нет редиректов (Prompt 03) |
| STDIO sandbox | Production Docker/Podman fail-closed; только opt-in `trusted_local_dev` ([MCP_STDIO_SANDBOX.md](../security/MCP_STDIO_SANDBOX.md)) |
| Жизненный цикл runtime | Состояния, таймауты, cancel, circuit breaker, кэш discovery, taxonomy ([MCP_OPERATIONS.md](../integrations/MCP_OPERATIONS.md)); SDK закреплён `mcp==2.3.0` |
| Честность | STDIO без `enabled_runtime` возвращает stub unimplemented (не фейковый success); сбои каталога отдают correlation_id |

**Остаточные разрывы:** пул долгоживущих сессий MCP; доверенные worker-бинарники (LibreOffice/git/ffmpeg) ещё не под тем же sandbox adapter; RLS fail-open (R-03).

---

## 5. Skills

Версионированные prompt-пакеты (`manifest.yaml` + `SKILL.md`). Выбор — keyword/intent/budget. **Не исполняются** как код; не могут расширять права. Evals измеряют **выбор**, а не успех выполнения tool.

---

## 6. Artifacts

Типизированные модели Pydantic → design system → рендереры OOXML/HTML/MD → visual QA (геометрия + опциональный vision) через изолированный render pipeline (LibreOffice PDF + raster; явный CI stub PDF) → ограниченный repair на типизированных моделях. Статусы: `structural_pass` / `visual_pass` / `render_failed` / `qa_skipped`. См. [RENDERING_AND_VISUAL_QA.md](../artifacts/RENDERING_AND_VISUAL_QA.md).

---

## 7. Jobs

Машина состояний Task с queued/running/retry/cancelled, lease heartbeat, max attempts, постановка в ARQ, cron восстановления stale. Подходящая основа для durable work; ужесточить multi-hub DB + RLS перед shared-tenancy production.

---

## 8. Клиенты

| Клиент | Auth | Примечания |
|--------|------|------------|
| Web | Bearer JWT | Только предупреждения lint; CSP в исходниках приложения не найден |
| VS Code | Login + сохранённые токены; device jobs | CSP + экранирование Markdown протестированы |
| Telegram | Bot token + привязка пользователя | Отдельный процесс |

---

## 9. Нейтральность провайдеров

Бизнес-tools/политика/MCP не импортируют vendor SDK по имени в проверенных доменных пакетах. Доступ к LLM — OpenAI-совместимый HTTP через ModelRouter / base URL из env; опциональный **compose**-сервис LiteLLM — подтверждать wiring runtime per instance (не считается GA по умолчанию).

---

## 10. Deploy / migrate

| Компонент | Путь |
|-----------|------|
| Compose | `deploy/docker/docker-compose.yml` (+ prod overlay) |
| Install/update | `deploy/scripts/install.sh`, `update.sh` |
| Backup/restore | `backup.sh` (pg_dump), `restore.sh` |
| Миграции | Alembic `0001`…`0005` в `packages/core` |

Drills в этой базовой линии не запускались.

---

## 11. Архитектурные неопределённости (кандидаты в ADR)

1. **Общий vs выделенный Postgres на hub** — определяет, является ли R-03 (RLS fail-open) P0.
2. **Проект как жёсткая граница authz** vs только hub — MCP grants неполные.
3. **Уровни доверия MCP** — только memory vs allowlisted STDIO vs internet HTTP.
4. **Quality gate артефактов** — advisory QA vs fail-closed доставка.
5. **Дорожная карта Skills** — остаться prompt packs vs sandboxed executors (потребуется новый ADR).

Не прятать эти выборы в код; писать ADR до крупных изменений (`10_ARCHITECTURE_BOUNDARIES`).

---

## 12. Сигнал качества базовой линии (не readiness)

- Ruff: pass  
- Pytest: 161 passed, 1 skipped  
- Web tsc/lint: pass (warnings)  
- Extension tests: 19 passed  

→ Инженерная базовая линия установлена. → **Не** одобрение коммерческого запуска.