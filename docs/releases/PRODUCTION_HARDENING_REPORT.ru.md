# Отчёт о production hardening

| Поле | Значение |
|-------|--------|
| Дата (UTC) | 2026-12-18 |
| Baseline HEAD (до работ) | `05a06c7` (Prompt 15 RC) |
| Фокус | P0 RLS + backup; P1 GitHub draft-PR, MCP regression, durable jobs evidence |
| Local Docker | **Недоступен** в этом проходе |
| CI Postgres | Используется для RLS suite после push |

## Исходное состояние

- RLS **fail-open** при unset `app.hub_id`.
- Runtime на superuser `aihub` → обход RLS.
- GitHub issue intake с handler **`echo`** несмотря на lifecycle plan.
- Рекомендация Prompt 15: `READY_FOR_LIMITED_BETA`.

## Исправления

### P0 (предыдущий проход)

RLS fail-closed `0008`, роль `aihub_app`, worker GUC, backup Fernet — см. английский отчёт.

### P1 (этот проход)

| Изменение | Модули |
|--------|---------|
| GitHub Issue → Draft PR | `github_workflow.py`, `github_issue_draft_pr`, `task_intake.py` |
| Token inject при execute | `TaskService._resolve_github_token` |
| CREATE_PR `draft` | `connectors/github.py` |
| MCP security regression | `tests/test_mcp_security_regression.py` |
| Durable jobs evidence | `tests/test_jobs_redis_pg_evidence.py` |
| Docs + RU | `GITHUB_ISSUE_DRAFT_PR(.ru).md`, FINAL_ACCEPTANCE, KNOWN_LIMITATIONS |

## Тесты (этот хост)

| Команда | Результат |
|---------|--------|
| `uv run pytest` (github/mcp/jobs/integrations/handlers) | **25 passed** |
| Live RLS / Compose restore_drill | **НЕ ЗАПУЩЕНО** локально |

## Остаточные риски

- Сценарий 7 всё ещё **PARTIAL**: draft PR есть; sandbox tests перед PR — нет.
- Visual QA / load / IDE signing — не в этом проходе.

## Статус

**`READY FOR LIMITED BETA`**

IDE: уже на `origin/main` (`b2494fc`); в этом проходе IDE не менялся.
