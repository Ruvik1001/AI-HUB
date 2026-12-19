# Прогресс исполнения

**Русский** | [English](PROGRESS.md)

Программа: коммерческая готовность AI-HUB + AI-HUB IDE.

Проверенные product HEAD до этой итерации документации:

| Репозиторий | SHA |
|-------------|-----|
| AI-HUB | `37fd50f38e98b45c66c237556fa716f50d70524e` |
| AI-HUB-IDE | `d760f6f6b1e76a6f369519453417dde1d5849976` |

## Трекер этапов

| Этап | Статус | Commit SHA | Push URL | Workflow run | Tests | Blockers |
|------|--------|------------|----------|--------------|-------|----------|
| 00_MASTER_RULES | DONE | n/a | n/a | n/a | n/a | нет |
| 01_AUDIT_BASELINE | DONE | `56cc29290baa49208ec3613b15c9ab6a443fd512` | https://github.com/Ruvik1001/AI-HUB/commit/56cc29290baa49208ec3613b15c9ab6a443fd512 | CI [50420541602](https://github.com/Ruvik1001/AI-HUB/actions/runs/50420541602) success | baseline в BASELINE.md; CI зелёный на docs SHA | Docker engine на ПК аудита недоступен; список Packages 403 |
| 02_MONOREPO_SERVICE_ARCHITECTURE | DONE | `a0e82a4d499e7832aff87edf0d11dc8832d5267f` (feature `5804f58`) | https://github.com/Ruvik1001/AI-HUB/commit/a0e82a4d499e7832aff87edf0d11dc8832d5267f | CI [50423669993](https://github.com/Ruvik1001/AI-HUB/actions/runs/50423669993) success | `test_service_isolation_prompt02` + Hub CI зелёный | Live MCP kill / двухрепликный LINK_CODES drill NOT RUN (Docker engine) |
| 03_BACKEND_PRODUCTION_HARDENING | DONE | `57478e2` (03a–03c) | https://github.com/Ruvik1001/AI-HUB/commit/57478e2c9f190e334e45f01e05ac549555ae6347 | 03c [50426030115](https://github.com/Ruvik1001/AI-HUB/actions/runs/50426030115) success | auth RLS, readyz, ARQ live, acceptance | NOT READY FOR PRODUCTION; полный restore/load/chaos открыты |
| 04_IDE_BRANDING_PRODUCTIZATION | NOT STARTED | | | | | |
| 05_VSCODE_EXTENSION_PRODUCTIZATION | IN PROGRESS | IDE `5c6f791a1c7887f3595a142df62c80893a5750b9` | https://github.com/Ruvik1001/AI-HUB-IDE/commit/5c6f791a1c7887f3595a142df62c80893a5750b9 | IDE CI [50471095923](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50471095923) success; Overlay [50471095927](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50471095927) success | typecheck; 52 tests; VSIX verify | install/activation smoke ещё Prompt 07; npm audit 7 moderate | |
| 06_RELEASE_AUTOMATION_AND_PUBLISHING | NOT STARTED | | | | | |
| 07_LOCAL_ARTIFACTS_PACKAGE | NOT STARTED | | | | | |
| 08_DEPLOYMENT_KIT_AND_SERVER_READINESS | NOT STARTED | | | | | |
| 09_PC_HANDOFF_DEPLOY_AND_TEST | NOT STARTED | | | | | пользователь ставит IDE/extension и даёт доступ к серверу |

## Доказательства промпта 01 (до commit)

Локально: Hub checks OK; pytest 574 passed, 3 skipped, 14 deselected; Factory 30 passed; Local AI 51 passed; IDE extension 52 passed; update tests 21 passed.

Remote на audited SHA: Hub CI 50415007468 success; IDE CI 50415706741 success; Overlay 50415706621 success.

Commit документации промпта 01:

| Репозиторий | SHA | Push | Workflow |
|-------------|-----|------|----------|
| AI-HUB | `56cc29290baa49208ec3613b15c9ab6a443fd512` | https://github.com/Ruvik1001/AI-HUB/commit/56cc29290baa49208ec3613b15c9ab6a443fd512 | CI [50420541602](https://github.com/Ruvik1001/AI-HUB/actions/runs/50420541602) **success** |
| AI-HUB-IDE | `1cc462907f3ff7524ff938bd3c7fbd84a633c414` | https://github.com/Ruvik1001/AI-HUB-IDE/commit/1cc462907f3ff7524ff938bd3c7fbd84a633c414 | CI [50420547769](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50420547769) **success**; Overlay [50420547702](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50420547702) **success** |

Последующий commit, который только записывает эти ID, получит свой SHA; его workflow нужно проверить отдельно.

## Доказательства промпта 02

Feature `5804f58` (MCP gateway, fail-closed packages, inbox/heartbeat, LINK_CODES Redis, каталог/Compose). CI на том SHA упал (`test_webhook_idempotent_task`). Fix `a0e82a4` регистрирует handlers в webhook intake.

| Поле | Значение |
|------|----------|
| AI-HUB HEAD (зелёный CI) | `a0e82a4d499e7832aff87edf0d11dc8832d5267f` |
| Push | https://github.com/Ruvik1001/AI-HUB/commit/a0e82a4d499e7832aff87edf0d11dc8832d5267f |
| Workflow | CI [50423669993](https://github.com/Ruvik1001/AI-HUB/actions/runs/50423669993) **success** |
| Процессы | API, mcp-gateway, worker (роли), bot, web, migrate, local-runtime — [SERVICE_CATALOG.ru.md](SERVICE_CATALOG.ru.md) |
| VERIFIED | architecture gates; remote MCP unreachable → API жив (unit); package fail-closed; inbox; Compose в CI |
| NOT RUN | live MCP kill/OOM; multi-replica LINK_CODES; measured throughput |

## Доказательства промпта 03

| Итерация | SHA | Workflow | Заметки |
|----------|-----|----------|---------|
| 03a | `07dae91` | [50424909999](https://github.com/Ruvik1001/AI-HUB/actions/runs/50424909999) success | Auth RLS |
| 03b | `3c6aafc` | [50425440636](https://github.com/Ruvik1001/AI-HUB/actions/runs/50425440636) success | Readyz + restore head |
| 03c | `57478e2` | [50426030115](https://github.com/Ruvik1001/AI-HUB/actions/runs/50426030115) success | Live ARQ + [BACKEND_PRODUCTION_ACCEPTANCE.ru.md](BACKEND_PRODUCTION_ACCEPTANCE.ru.md) |

Вердикт: **NOT READY FOR PRODUCTION**.

## Честный статус относительно критериев завершения программы

| Критерий | Статус |
|----------|--------|
| Границы сервисов Hub | PARTIAL (каталог + mcp-gateway + role workers VERIFIED в CI; Memory/Notify ещё пакеты) |
| Изоляция критических отказов | PARTIAL (remote MCP + worker fail-closed + production readyz VERIFIED; live kill/OOM NOT RUN) |
| Контракты API и ownership | PARTIAL |
| Обязательные тесты и CI | PARTIAL (Prompt 03 CI зелёный; chaos/load/E2E ещё отсутствуют) |
| IDE ставится/обновляется/удаляется | NOT_IMPLEMENTED |
| VSIX | IMPLEMENTED_NOT_VERIFIED |
| Releases | NOT_IMPLEMENTED |
| artifacts на этом ПК | NOT_IMPLEMENTED |
| Deployment kit на staging | NOT_IMPLEMENTED |
| Полный EN/RU набор | PARTIAL |
| Финальный отчёт | NOT_IMPLEMENTED |
