# Базовая линия качества

**Зафиксировано:** 2026-12-18 на Windows host (PowerShell), репозиторий `d:\Project\AI-HUB`.

## Выполненные команды (этот аудит)

| Проверка | Команда | Результат |
|-------|---------|--------|
| Ruff | `uv run ruff check .` | **PASS** (exit 0) — «All checks passed!» |
| Pytest (SQLite unit, LLM_MOCK) | `uv run pytest -q` | **PASS** — **84 passed** за ~38s |
| Compose (dev) | `docker compose -f deploy/docker/docker-compose.yml config --quiet` | **PASS** (exit 0) |
| Web lint | `cd apps/web && npm run lint` | **PASS** с предупреждениями (hooks deps на chat/tasks; font в layout) |
| Web build | `cd apps/web && npm run build` | **PASS** (exit 0) |
| VS Code typecheck | `cd apps/vscode-extension && npx tsc -p . --noEmit` | **PASS** (exit 0; после npm ci при необходимости) |
| Migrate import | `uv run python -c "... upgrade_head ..."` | Функция импортируема; ревизии `0001`, `0002` в списке |
| Локальный Alembic → Postgres `localhost:5432` | как в CI `upgrade_head(postgresql+asyncpg://aihub:aihub@localhost:5432/aihub)` | **FAIL / недоступно** — `ConnectionResetError` (нет пригодного local Postgres в этой сессии) |
| pip-audit | попытка; неверный путь reqs в этой сессии | **NOT RUN успешно** |
| gitleaks | локально не запускался | **NOT RUN** (job CI существует) |
| CI Postgres+Redis integration subset | локально не перезапускался | **NOT RUN здесь** (определено в `.github/workflows/ci.yml`) |
| `docker-compose.prod.yml` config | не запускался | **NOT RUN** |
| Bot tests / chat E2E | n/a | **NO SUITE** |
| Artifact factory / golden OOXML | structural | `tests/test_artifact_factory.py` (LO опционально) |
| Официальный импорт `mcp` / `litellm` | `importlib.util.find_spec` | Оба **False** |

## Ссылка на CI (ожидается на GitHub)

Из `.github/workflows/ci.yml`:

- python: uv sync, ruff, pytest (sqlite), alembic upgrade на service Postgres, integration subset на Postgres+Redis, gitleaks CLI, pip-audit  
- compose: только dev compose config  
- web: npm ci, lint, build  

**Расширение launch CI (2026-12-18):** typecheck+test vscode-extension, prod compose config, более широкий Postgres integration subset (MCP/product/integrations/ops/artifacts/tenancy), migration smoke, SBOM/Trivy/npm-audit как **report-only** (`continue-on-error`). Всё ещё отсутствует: bot E2E, полный behavioral suite RLS, signed releases, опубликованные performance numbers.

## Безопасность / UX / качество артефактов (оценка baseline)

| Измерение | Baseline | Доказательства |
|-----------|----------|----------|
| Auth | JWT + bcrypt присутствуют | tests_health_and_auth |
| Tool policy | default-deny allowlist | test_policy_engine, test_ssh_security |
| MCP | experimental; deny без grant; без фальшивого runtime success | test_mcp_and_memory |
| Product honesty API | capabilities statuses | test_product_surface |
| Artifact QA | structural OOXML + typed models; LO PDF опционально | `artifact_factory`; call-count gates промежуточные |
| VS Code UX | plain text bubbles | chatPanel.ts textContent |
| Tenancy tests | SQLite hub filters | test_tenancy_leak; **не** RLS |

Субъективные оценки избегаются; использовать pass/fail + «absent» выше.

## Как обновить этот baseline

Перезапускать строки PASS после каждого milestone P0/P1; дописывать дату и commit SHA. Никогда не заявлять, что проверка прошла, без результата команды.