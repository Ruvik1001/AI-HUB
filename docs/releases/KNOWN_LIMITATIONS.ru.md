# Известные ограничения — RC 2026-12-18

Честные ограничения для пилотов и маркетинга. Статусы функций в [docs/features.ru.md](../features.ru.md) по-прежнему действуют (`beta` / `experimental`).

## Platform

| Область | Ограничение |
|------|------------|
| Multi-hub на одном Postgres | RLS **fail-closed** (пустой `app.hub_id` → 0 строк). Shared multi-hub в одной БД по-прежнему **unsupported** для коммерции — выделенная БД на hub |
| MCP | Пути STDIO/HTTP — **beta**; OAuth MCP remote lifecycle не принят E2E |
| Artifact visual QA | Структурный/golden path в CI; визуальный LibreOffice опционален/пропускается |
| Skills | Execution evals есть в suite; не гарантия качества live chat tool steering |
| Integrations | GitHub issues открывают **draft** PR (triage note) после approval; без auto-merge; **без** sandbox test run — не заявляйте полный coding agent GA |
| Ops incidents | In-memory/sim paths сильны; durability при multi-process нужен staging chaos |
| LLM quality | Contract/unit PASS; live multi-provider tool matrix NOT RUN; mock evals нельзя маркетить как quality SLO |
| Scale | Multi-node soak **не** в CI |
| Auto-migrate | Production должен держать `AIHUB_AUTO_MIGRATE=0`; migrate job один раз на релиз |

## AI-HUB IDE

| Область | Ограничение |
|------|------------|
| Заявленные платформы | Только **linux-x64** и **windows-x64 overlay-packages** |
| Окно Electron IDE / installers | **Не заявлены**; локальная сборка Electron исторически блокировалась (Node pin) |
| macOS / ARM | Не заявлены |
| Канал обновлений `stable` | Требуется ключ подписи; иначе только unsigned-preview |
| Публикация Open VSX | Workflow описан; пакет **не** опубликован в этом RC |
| Marketplace | Никогда не использовать — только Open VSX или bundled |
| Branding | Независимая дистрибуция Code-OSS; не Visual Studio Code / Microsoft |

## Документация / процесс

| Область | Ограничение |
|------|------------|
| E2E сценарии 1–10 | Исторический FINAL_ACCEPTANCE: 0 полных PASS — не противоречить |
| Staging / prod digests | Процедуры написаны; этот RC не продвигал digests |
| Backup / restore | Скрипты + CI marker drill есть; drill проверяет alembic head `0010_job_envelope`, но это **не** полный restore схемы Hub. Без Docker: live drill **NOT RUN**. Production DR не заявлять без staging dump + API smoke PASS |

## Допустимые заявления для пилота

- «Self-hosted пилот AI-HUB Platform (`0.2.0-pilot`) с зелёным автоматическим unit/integration suite.»
- «IDE overlay AI-HUB закрепляет Code-OSS 1.151.0 (см. IDE `UPSTREAM`); desktop installers не заявлены.»
- «MCP и skills доступны при beta trust/grant policies.»

## Запрещённые заявления (до смены доказательств)

- Enterprise multi-tenant SaaS ready
- MCP / visual QA / coding-agent **GA**
- Подписанные stable IDE installers для всех ОС
- Доказанные RPO/RTO без restore drill
- Любой Microsoft Marketplace или торговая марка VS Code как собственный бренд