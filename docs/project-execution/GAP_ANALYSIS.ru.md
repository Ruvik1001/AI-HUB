# Gap analysis — промпт 01

**Русский** | [English](GAP_ANALYSIS.md)

SHA: AI-HUB `37fd50f`, AI-HUB-IDE `d760f6f`. Классификация: **дефект**, **нет реализации**, **нет доказательства**, **ограничение платформы**, **решение владельца**.

## P0

### G-P0-01 Auth и fail-closed RLS

Тип: дефект пути кода + нет live-доказательства. `login`/`register` читают `users` без `set_hub_rls`. Prod API использует `aihub_app`. Политика `0008` fail-closed. Docker на ПК аудита недоступен; CI RLS не вызывает `/api/v1/auth/login`. Риск: вход на prod не работает. Исправление: выставлять RLS на auth-транзакциях и добавить Postgres-тест. Совместимость: поля API не меняются.

### G-P0-02 MCP / artifacts / coding / device gateway в процессе API

Тип: нет изоляции. Доказательство: импорты в `chat.py` / `mcp.py`, in-process pool и registry. Риск: зависание MCP валит request process. Исправление: strangler в отдельные процессы. Приёмка: kill sidecar, `/livez` и login живы.

### G-P0-03 Нет заявленного desktop installer; нет папки artifacts

Тип: нет реализации и evidence. `claimed: []`, installer success false, `artifacts/` отсутствует. Приёмка: файл installer, smoke install/uninstall, SHA-256.

## P1

- **G-P1-01** Два extension и версии `0.5.1` / `0.5.3` / `0.5.4`. Нужно решение владельца и синхронизация матрицы.
- **G-P1-02** Worker image может не содержать `ai-hub-integrations`. Import error глотается.
- **G-P1-03** Inbox не на execute path; heartbeat один раз до handler; lease 120s.
- **G-P1-04** In-memory `LINK_CODES`, device gateway, MCP pool — небезопасно для двух реплик API.
- **G-P1-05** `/readyz` не падает без worker/Redis.
- **G-P1-06** Нет icon pack; IDE не стартует Runtime.
- **G-P1-07** Нет GitHub Releases, пустой `updateUrl`, Open VSX не опубликован.
- **G-P1-08** Пробелы тестов: sqlite+mock default, нет Playwright/bot/installer smoke, live LLM skip.
- **G-P1-09** У worker нет HTTP health.

## P2

- Устаревшие `KNOWN_LIMITATIONS` (RLS fail-open) и restore evidence.
- `extract_memory` = unimplemented.
- Дрейф DATA_OWNERSHIP vs models.
- Нет Prometheus/OTel в compose.
- Restore drill проверяет marker; seed alembic `0009`.
- Branch protection отсутствует (решение владельца).
- IDE: нет nls; README extension скопирован с Factory.
- Локальный Python 3.11 vs CI 3.12.

## P3

- Warning un-awaited AsyncMock.
- Список GitHub Packages недоступен (403).
- macOS/ARM не заявлены.
- `default-settings.json` не применяется скриптами.

## Снимок требований

| Требование | Статус | Приоритет | Итерация | Приёмка |
|------------|--------|-----------|----------|---------|
| Независимые процессы Hub | PARTIAL | P0 | 02 | isolation test |
| Изоляция MCP/sandbox/artifacts | NOT_IMPLEMENTED | P0 | 02 | kill sidecar |
| Auth при fail-closed RLS | IMPLEMENTED_NOT_VERIFIED | P0 | 03 | Postgres login |
| Durable jobs | PARTIAL | P1 | 02/03 | duplicate + long job |
| API contracts | PARTIAL | P1 | 05 | contract + matrix |
| Data ownership docs | PARTIAL | P2 | 03 | docs vs models |
| CI на audited SHA | VERIFIED | P0 | keep | workflows |
| Desktop installer | NOT_IMPLEMENTED | P0 | 04 | VM smoke |
| VSIX | IMPLEMENTED_NOT_VERIFIED | P1 | 05/07 | package + install |
| GitHub releases | NOT_IMPLEMENTED | P1 | 06 | URL + checksums |
| artifacts на этом ПК | NOT_IMPLEMENTED | P0 | 07 | файлы + SHA-256 |
| Deployment kit | NOT_IMPLEMENTED | P1 | 08 | staging |
| EN/RU | PARTIAL | P2 | каждая | check_docs_ru |
| Signing | BLOCKED | P1 | 06 | verify или unsigned |

## Разделение категорий

Дефекты: auth RLS, версии клиентов, worker deps, readyz, устаревшие docs, seed drill, test warning.

Нет реализации: изоляция, inbox/heartbeat, multi-replica, worker health, installer, icons, Runtime lifecycle, releases, extract_memory, observability stack.

Нет evidence: live Postgres auth, Hub↔IDE E2E, VM installer, Playwright, live LLM, полный restore, Packages.

Платформа: нет notarization, Spectre libs на локальном VS, Docker engine down, нет `read:packages`.

Решения владельца: branch protection, линейка Factory vs IDE extension, signing credentials, scope macOS/ARM.
