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
| 04_IDE_BRANDING_PRODUCTIZATION | DONE | IDE `088602d37b1b2a7949ff01270c9f60eca201f4a0` | https://github.com/Ruvik1001/AI-HUB-IDE/commit/088602d37b1b2a7949ff01270c9f60eca201f4a0 | IDE CI [50504223679](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50504223679) success; Overlay [50504223731](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50504223731) success | overlay grep clean; Chat/onboarding → `aihub.openChat` | Stable unclaimed; clean VM NOT RUN |
| 05_VSCODE_EXTENSION_PRODUCTIZATION | DONE | IDE `5c6f791a1c7887f3595a142df62c80893a5750b9` | https://github.com/Ruvik1001/AI-HUB-IDE/commit/5c6f791a1c7887f3595a142df62c80893a5750b9 | IDE CI [50471095923](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50471095923) success; Overlay [50471095927](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50471095927) success | typecheck; 52 tests; VSIX verify; isolated VS Code install/activation | npm audit 7 moderate; CLI VSIX в собранную IDE FAIL |
| 06_RELEASE_AUTOMATION_AND_PUBLISHING | DONE | Hub `93c59bd85643b37846be5a38676b8fb687e816f3`; IDE `c2e78995fcce6be2fdd0743e3f75df26f18a410f` | https://github.com/Ruvik1001/AI-HUB/commit/93c59bd85643b37846be5a38676b8fb687e816f3 | Hub Release [50506496586](https://github.com/Ruvik1001/AI-HUB/actions/runs/50506496586) success; IDE Release [50507295213](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50507295213) success | Trivy CRITICAL 0; GHCR digest pull-back; IDE signed preview | Stable отказ; Open VSX не опубликован; Cosign UNVERIFIED |
| 07_LOCAL_ARTIFACTS_PACKAGE | DONE | IDE installer `8de682d955c9590262d0ce6347137c5b6495c72f` | https://github.com/Ruvik1001/AI-HUB-IDE/commit/8de682d955c9590262d0ce6347137c5b6495c72f | IDE CI [50491762838](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50491762838); installer [50491897645](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50491897645) success | VSIX + unsigned Setup EXE в `artifacts/`; isolated install/launch/upgrade/uninstall | platform unclaimed; clean VM NOT RUN; Copilot copy remains |
| 08_DEPLOYMENT_KIT_AND_SERVER_READINESS | DONE | Hub `9b51956ef66ec43764e267f67cb78ae099245254` | https://github.com/Ruvik1001/AI-HUB/commit/9b51956ef66ec43764e267f67cb78ae099245254 | CI [50479683689](https://github.com/Ruvik1001/AI-HUB/actions/runs/50479683689) success | compose `/readyz` smoke PASS в CI; secret-free kit copied | local Compose smoke NOT RUN (Docker Hub pull hang); no server session |
| 09_PC_HANDOFF_DEPLOY_AND_TEST | BLOCKED | | | | | нужна ротация доступа и non-root SSH; утёкший root-пароль не использовался |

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
| IDE ставится/обновляется/удаляется | PARTIAL (unsigned Windows installer собран; isolated install/launch/upgrade/uninstall PASS; platform unclaimed; Copilot copy remains) |
| VSIX | PARTIAL (VS Code host smoke PASS; CLI VSIX в собранную IDE FAIL: bundled extension считается built-in) |
| Releases | PARTIAL (Hub `v0.3.1-pilot` и IDE `ide-v0.2.2-preview+oss.1.151.0` опубликованы; Stable отказ; деплой сервера BLOCKED) |
| artifacts на этом ПК | DONE (файлы есть, checksums записаны; installer unclaimed) |
| Deployment kit на staging | PARTIAL (kit committed; CI compose `/readyz` PASS; staging и local Compose smoke NOT RUN) |
| Полный EN/RU набор | PARTIAL |
| Финальный отчёт | PARTIAL (evidence 06–08 записан; Prompt 09 не стартовал) |

## Доказательства промпта 06

Независимые версии: Backend `0.2.0-pilot`, IDE `0.1.0-preview`, Extension `0.5.4`, Local Runtime `0.1.0`, bundle schema `1`, pin Code-OSS `1.151.0`, Alembic head `0010_job_envelope`. Контракт: `docs/contracts/HUB_IDE_CONTRACT.json`.

| Поле | Значение |
|------|----------|
| Hub docs SHA | `55ce7c3a2e7d8b0985dbb649e854344f3c26dd42` |
| Hub CI | [50475468158](https://github.com/Ruvik1001/AI-HUB/actions/runs/50475468158) **success** |
| Hub Release | [50475024069](https://github.com/Ruvik1001/AI-HUB/actions/runs/50475024069) **failure** — fail-closed Trivy CRITICAL на Debian 12 (`zlib1g` CVE-2023-45853 `will_not_fix`, плюс ffmpeg/mbedtls/sqlite/libxml2/glib) |
| Hub GitHub Releases | пусто |
| IDE preview SHA | `6b0313e788c31709270826b683cfc6559f3cf8ff` |
| IDE preview | https://github.com/Ruvik1001/AI-HUB-IDE/releases/tag/ide-v0.1.0-preview+oss.1.151.0 (не перезаписывать) |
| Signing / environments | secrets `0` / environments `0` в обоих репозиториях |
| Stable / Open VSX | отказ / не опубликован |

Следующий шаг образов Hub — rebase базового дистрибутива. Scan gate не ослаблялся.

## Доказательства промпта 07

Локальный путь: `D:\Project\AI-HUB-COMPONENTS\artifacts`. Бинарники в Git не входят.

| Артефакт | Байты | SHA-256 |
|----------|-------|---------|
| `VSCode-Extension/0.5.4/ai-hub-0.5.4.vsix` | 93273 | `a2c4a3a1c00996b0054151525f92a0744ef1e8b97f3b2002d6f65a1998d76e12` |
| `AI-HUB-IDE/0.1.0-preview/windows-x64/VSCodeSetup.exe` | 238346903 | `dcbda1a246f423ace6b680429bec269d6daf715b076d5c43e73abdb00fd5eef7` |

Источник installer: IDE `8de682d955c9590262d0ce6347137c5b6495c72f`, CI [50491762838](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50491762838) success, Overlay [50491762855](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50491762855) success, Electron installer [50491897645](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50491897645) success. Unsigned. `desktop_installers.claimed=[]`.

Изолированный smoke на этом ПК, каталог `%TEMP%\aihub-ide-smoke-7\install`: тихая установка PASS; CLI `1.151.0` / `b0a88f1ae0e77a6c2f8c67a67ff4f514ab307a97` / `x64`; GUI с брендом `AI-HUB IDE`; встроенный `ai-hub.ai-hub` `0.5.4` активировался; тихое обновление PASS; удаление PASS; маркер user-data сохранён. Clean VM NOT RUN. CLI-установка VSIX в собранную IDE FAIL. Тексты Copilot/VS Code в onboarding остаются. Обновление внутри workspace Cursor упало, потому что `Cursor.exe` держал `node_modules.asar`.

## Доказательства промпта 08

Hub SHA `9b51956ef66ec43764e267f67cb78ae099245254`, CI [50479683689](https://github.com/Ruvik1001/AI-HUB/actions/runs/50479683689) **success**, включая disposable production `/readyz` smoke. Production `/readyz` по-прежнему требует worker heartbeat. Secret-free kit скопирован в `artifacts/deployment-kit`. Local Compose smoke на этом ПК NOT RUN после зависшего pull Docker Hub. Подключения к серверу не было, credentials не запрашивались, Prompt 09 не стартовал.

Позже понадобятся: доступ к целевому хосту, учётка деплоя, pull из registry, DNS/TLS, escrow backup. В этой итерации они не запрашивались.

Последующий docs commit с этими ID проверяется на своём SHA.

## Итерация production surfaces

Независимые версии: Backend `0.3.0-pilot`, IDE `0.2.0-preview`, Extension `0.6.0`, Local Runtime `0.1.0`, схема bundle `1`, pin Code-OSS `1.151.0`, Alembic head `0011_user_providers`.

| Поле | Значение |
|------|----------|
| Hub feature SHA | `0f9c0c2c3b4ec2ced1c3322abf3b33a770316ba1` |
| Hub CI | [50504223763](https://github.com/Ruvik1001/AI-HUB/actions/runs/50504223763) **success** |
| IDE feature SHA | `088602d37b1b2a7949ff01270c9f60eca201f4a0` |
| IDE CI / Overlay | [50504223679](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50504223679) / [50504223731](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50504223731) **success**; overlay grep clean |
| Локальный Hub pytest | 604 passed, 21 skipped |
| Локальный web UI | Models BYO + пустой список узлов; Chat `node: hub` + mock-ответ; Tasks Wait/Monitor |
| Runtime images | rebase на Trixie; локальный Trivy CRITICAL 0 на worker и API без voice; GHCR republish ждёт `v0.3.0-pilot` |
| Перевод промптов | opt-in, fail open; оценки на sample RU не показали экономию, default остаётся выключенным; live-замер с локальной моделью NOT RUN |
| Подпись | самоподписанные secrets в GitHub; Stable по-прежнему запрещён без claimed installer и clean VM smoke |
| Dedicated server | BLOCKED до ротации пароля, отключения password login и non-root deploy key; утёкший пароль не использовался |
| Опубликованный IDE preview | `ide-v0.1.0-preview+oss.1.151.0` нельзя перезаписывать |

Этот docs commit фиксирует ID и проверяется на своём SHA.

## Закрытие preview-релиза

| Поле | Значение |
|------|----------|
| Hub tag / release | `v0.3.0-pilot` на `93c59bd85643b37846be5a38676b8fb687e816f3`; [Release 50506496586](https://github.com/Ruvik1001/AI-HUB/actions/runs/50506496586) **success**; https://github.com/Ruvik1001/AI-HUB/releases/tag/v0.3.0-pilot |
| Hub CI на SHA релиза | [50505997779](https://github.com/Ruvik1001/AI-HUB/actions/runs/50505997779) **success** |
| GHCR digests | api `sha256:e8181009e82218c1880d7dab6ef33cadd53d6836bea75cec360366dfa621c731`; worker `sha256:67d3ff7fdcf32932c4470e1175b4e49350d4f2c25a2730835c8b771c08dd49a5`; migrate `sha256:5f47c3bd3e284352825b674a1b460e21eebde9feb8900e07a8e04ca8ce980a79`; mcp-gateway `sha256:370e1300673256a5d9cefd88972feb1bd53f1cfc66feaad5d31fa903d64de37d` |
| Trivy | fail-closed CRITICAL scan pulled `aihub-api:rc` и `aihub-worker:rc` (Debian 13.8) = 0; gate не ослаблялся |
| Catalog load/chat | live loopback: load/chat/unload `catalog/fixture-tiny` PASS; pytest 607 passed, 21 skipped |
| IDE tag / release | `ide-v0.2.1-preview+oss.1.151.0` на `c2e78995fcce6be2fdd0743e3f75df26f18a410f`; [Release 50507295213](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50507295213) **success**; подписанный `release.json`; checksum re-download OK |
| Сохранённые IDE tags | `ide-v0.1.0-preview+oss.1.151.0` и `ide-v0.2.0-preview+oss.1.151.0` не перемещались. GitHub Release 0.2.0 существует; workflow упал на post-publish checksum, потому что подпись шла после `SHA256SUMS.txt`. Релиз не перезаписывался. |
| Подпись | самоподписанный update key подписал preview 0.2.1; Stable отказ; Cosign UNVERIFIED; desktop installers unclaimed |
| Dedicated server | BLOCKED до ротации пароля, отключения password login и non-root deploy key; утёкший пароль не использовался; серверной сессии не было |

Этот docs commit фиксирует ID и проверяется на своём SHA.

## Preview 0.3.1-pilot / 0.2.2-preview

Независимые версии: Backend `0.3.1-pilot`, IDE `0.2.2-preview`, Extension `0.6.0`, Local Runtime `0.1.0`, схема bundle `1`, pin Code-OSS `1.151.0`, Alembic head `0011_user_providers`.

| Поле | Значение |
|------|----------|
| Hub tag / release | `v0.3.1-pilot` на `1243de74d692b1f1709bf2de11e95d7b3553b5fa`; [Release 50520006041](https://github.com/Ruvik1001/AI-HUB/actions/runs/50520006041) **success**; https://github.com/Ruvik1001/AI-HUB/releases/tag/v0.3.1-pilot |
| Hub CI на SHA релиза | [50519543273](https://github.com/Ruvik1001/AI-HUB/actions/runs/50519543273) **success** |
| GHCR digests | api `sha256:bed4886ea70fc99b2ce61f732e27b18e21df4686b59755c41c81212f1e430523`; worker `sha256:8d255ff2a54c3b39d2bfbf7359bbc189d141454a0119a1e95ae77c9ffcc63786`; migrate `sha256:f5c47fde01b88e634f78c954c7e50751bb8c7ce04e6247bc56c030c86ef5ac52`; mcp-gateway `sha256:588b700214809e76e9b8b73b33f630a9cf5c8521afa038f93e5a892a7008e15d` |
| Trivy | fail-closed CRITICAL scan после pull-back по digest; gate не ослаблялся |
| IDE tag / release | `ide-v0.2.2-preview+oss.1.151.0` на `0cce89e5e5dda5a820c7e60f407430a4b3f95546`; [Release 50520007928](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50520007928) **success**; подписанный `release.json`; checksum re-download OK |
| IDE CI / Overlay | [50519541969](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50519541969) / [50519541952](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50519541952) **success** |
| Сохранённые tags | `v0.3.0-pilot`, `ide-v0.1.0-preview+oss.1.151.0`, `ide-v0.2.0-preview+oss.1.151.0` и `ide-v0.2.1-preview+oss.1.151.0` не перемещались |
| Подпись | самоподписанный update key подписал preview 0.2.2; Stable отказ; Cosign UNVERIFIED; desktop installers unclaimed |
| Dedicated server | BLOCKED до ротации пароля, отключения password login и non-root deploy key; утёкший пароль не использовался; серверной сессии не было |

Этот docs commit фиксирует ID и проверяется на своём SHA.
