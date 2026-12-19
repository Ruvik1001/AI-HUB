# Базовая линия — forensic-аудит промпта 01

**Русский** | [English](BASELINE.md)

Дата аудита: 2026-12-19 (UTC+3). Репозитории проверены на SHA ниже. Продуктовый код до фиксации baseline не менялся.

Документ фиксирует **факты**. Статусы: `VERIFIED`, `IMPLEMENTED_NOT_VERIFIED`, `PARTIAL`, `BLOCKED`, `NOT_IMPLEMENTED`.

## 1. Идентичность репозиториев

| Поле | AI-HUB | AI-HUB-IDE |
|------|--------|------------|
| Remote | https://github.com/Ruvik1001/AI-HUB | https://github.com/Ruvik1001/AI-HUB-IDE |
| Default branch | `main` | `main` |
| Локальная ветка / upstream | `main` tracks `origin/main` | `main` tracks `origin/main` |
| HEAD SHA | `37fd50f38e98b45c66c237556fa716f50d70524e` | `d760f6f6b1e76a6f369519453417dde1d5849976` |
| Дата HEAD | 2026-12-19 03:02:38 +0300 | 2026-12-19 03:07:57 +0300 |
| Сообщение HEAD | Allowlist security-eval fixtures for gitleaks and neutralize fake API key. | Add Russian sibling for Local AI Manager progress note. |
| Рабочее дерево на старте аудита | чистое | чистое |
| Теги | нет | нет |
| GitHub Releases | нет | нет |
| Лицензия (GitHub API) | MIT | Other / `NOASSERTION` (файл `LICENSE` — MIT) |
| Видимость | public | public |
| Branch protection на `main` | не настроена (HTTP 404) | не настроена (HTTP 404) |
| Аккаунт `gh` | `Ruvik1001`; права admin/push | то же |
| Список GitHub Packages | `BLOCKED` — нет scope `read:packages` (HTTP 403) | то же |

Незакоммиченных файлов на старте аудита не было.

## 2. GitHub Actions на проверенных SHA

### AI-HUB `37fd50f38e98b45c66c237556fa716f50d70524e`

| Workflow | Run ID | Status | Conclusion |
|----------|--------|--------|------------|
| CI | [50415007468](https://github.com/Ruvik1001/AI-HUB/actions/runs/50415007468) | completed | success |

Jobs: `python`, `compose`, `web`, `vscode-extension`, `local-ai`, `local-ai-windows`, `container-scan`, `gates` — все `success`. Job `container-scan` помечен `continue-on-error: true` и не входит в P0 `gates`. `npm audit` в `web` — только отчёт.

Для этого SHA нет `cancelled` / job-level `in_progress`. Более ранние push 2026-12-18/19 падали и перекрыты `37fd50f`.

Запусков `release.yml` нет.

Restore drill в логах CI: `RESTORE_DRILL_OK duration_sec=13`. Проверяется disposable Postgres и `drill_marker`, не сценарии Hub после restore. В git файл `docs/releases/RESTORE_DRILL_EVIDENCE.md` всё ещё **NOT RUN**. Скрипт сидирует `alembic_head: 0009`, код на `0010`.

### AI-HUB-IDE `d760f6f6b1e76a6f369519453417dde1d5849976`

| Workflow | Run ID | Status | Conclusion |
|----------|--------|--------|------------|
| CI | [50415706741](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50415706741) | completed | success |
| Overlay build | [50415706621](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50415706621) | completed | success |

Jobs CI: `overlay-docs`, `extension`, `gallery-security` — success. Overlay matrix linux-x64 и windows-x64 — success. Пропуск smoke чужой ОС внутри matrix job — условие runner, не зачёт продуктового теста.

Запусков `electron-installer.yml` и `release.yml` на момент аудита нет.

## 3. Локальные команды baseline

Хост: Windows 10. Python **3.11.9** (CI — 3.12). Node **v24.22.3**. uv **0.13.6**. Docker CLI есть; **engine недоступен**. Локальный Compose / restore / живой Postgres **не запускались**.

Команды выполнены **до** записи этих документов и **без** изменения продуктового кода.

### AI-HUB

| Команда | Результат |
|---------|-----------|
| `uv run python scripts/check_version.py` | OK `0.2.0-pilot` / `0.2.0a0` |
| `uv run ruff check .` | passed |
| `uv run python scripts/check_architecture.py` | OK |
| `uv run python scripts/check_docs_ru.py` | `docs_ru_ok` |
| `python scripts/check_hub_ide_contract.py` | контракт совпадает |
| `uv run python scripts/check_license_policy.py` | OK |
| pytest sqlite, маркеры `not postgres and not libreoffice` | **574 passed, 3 skipped, 14 deselected** |
| Factory extension typecheck + test | **30 passed** |
| Local AI подмножество | **51 passed** |

Skipped **не** считаются passed:

| Тест | Причина |
|------|---------|
| `tests/test_llm_providers.py:156` | не задан `AIHUB_LLM_EVAL_LIVE` |
| `tests/test_local_runtime_integration.py:263` | нет `ollama` в PATH |
| `tests/test_mcp_stdio_sandbox.py:221` | семантика killpg на Windows |

Deselected: 14 тестов `postgres` / `libreoffice`. Default pytest — sqlite + mock. Это не доказательство полной интеграции.

### AI-HUB-IDE

| Команда | Результат |
|---------|-----------|
| `python scripts/check_docs_ru.py` | `docs_ru_ok` |
| `node scripts/check-hub-ide-contract.mjs` | совпадает |
| `node scripts/check-gallery.mjs` | Open VSX, Marketplace отсутствует |
| `extensions/ai-hub` `npm test` | **52 passed** |
| `npm run test:update` | **21 passed** |

Сборка Electron installer и smoke install/update/uninstall в этом аудите **NOT RUN**. Последняя запись `ELECTRON_INSTALLER_STATUS.md`: **success false** (MSB8040).

## 4. Версии и совместимость

| Элемент | Значение |
|---------|----------|
| Hub product | `0.2.0-pilot` |
| Hub Python package | `0.2.0a0` |
| API | `/api/v1` |
| Alembic head | `0010` |
| Local Runtime | пакет `0.1.0`, API `1.0.0`, loopback `:8741` |
| IDE extension | `ai-hub` `0.5.4` |
| Factory extension | `ai-hub-factory` `0.5.1` |
| Контракт | extension `0.5.4`, Hub `0.2.0-pilot`, host `1.151.0` |
| Code-OSS | `1.151.0` / `b0a88f1ae0e77a6c2f8c67a67ff4f514ab307a97` |

Дрейф версий: контракт **0.5.4**, Factory **0.5.1**, IDE CHANGELOG до **0.5.3**. Матрица Hub пишет клиент `0.5.4` и смешивает деревья IDE и vscode-extension.

## 5. Связка Backend ↔ IDE ↔ Extension ↔ Local Runtime

Контрактные unit-проверки прошли. Живой E2E Hub↔IDE в этом аудите не запускался. IDE умеет ходить в Local Runtime по loopback, но не устанавливает и не стартует процесс Runtime. Device gateway Hub держит реестр в памяти процесса API.

## 6. Локальная папка artifacts

`D:\Project\AI-HUB-COMPONENTS\artifacts\` **не существует**.

## 7. Чего baseline не доказывает

Production readiness, Stable IDE, HA, качество live LLM, desktop installer, подписанные релизы, содержимое GitHub Packages, login на Postgres под `aihub_app` + fail-closed RLS.

См. [REPOSITORY_MAP.ru.md](REPOSITORY_MAP.ru.md), [GAP_ANALYSIS.ru.md](GAP_ANALYSIS.ru.md), [IMPLEMENTATION_ROADMAP.ru.md](IMPLEMENTATION_ROADMAP.ru.md), [PROGRESS.ru.md](PROGRESS.ru.md).
