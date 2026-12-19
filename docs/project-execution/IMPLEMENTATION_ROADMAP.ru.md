# План реализации — промпт 01

**Русский** | [English](IMPLEMENTATION_ROADMAP.md)

Каждая итерация: небольшой scope, локальные тесты, документация EN/RU, commit, push, проверка workflow на новом SHA. Следующий промпт не начинать, пока обязательные checks не зелёные или внешний blocker не зафиксирован.

Приоритеты: сохранить `main`; изолировать failure domains; security/data; backend tests; IDE installers; packaging extension; releases; локальные artifacts; deployment kit; staging E2E.

В промпте 01 релизы и destructive migration не выполняются.

## Последовательность

| Итер | Промпт | Scope | Gaps | Тесты | Docs |
|------|--------|-------|------|-------|------|
| 01 | Audit baseline | этот набор документов | инвентаризация | см. BASELINE | `docs/project-execution/*` |
| 02a | Архитектура сервисов | границы процессов; fail startup worker при отсутствии пакетов роли | G-P1-02, G-P1-09 | worker unit + architecture | architecture EN/RU |
| 02b | Вынести MCP STDIO из API | API проксирует; сессии в MCP process | G-P0-02 | kill MCP, API `/livez` | contracts |
| 02c | Вынести sandbox / тяжёлые artifacts | worker/sidecar | G-P0-02 | isolation test | то же |
| 02d | Durable execution | inbox; heartbeat loop; persist `LINK_CODES` | G-P1-03, G-P1-04 | duplicate delivery; two-process link | JOBS docs |
| 03a | Auth RLS | `set_hub_rls` на login/register/refresh | G-P0-01 | Postgres auth as `aihub_app` | security |
| 03b | Readyz и restore honesty | production readyz; drill Alembic `0010`; обновить limitations | G-P1-05, G-P2-01, G-P2-05 | health tests | KNOWN_LIMITATIONS |
| 03c | CI evidence | подмножество без `AIHUB_SKIP_ARQ` | G-P1-08 | integration | TEST_STRATEGY |
| 04a | Иконки IDE | оригинальные icons; `default-settings.json` | G-P1-06, G-P3-04 | overlay-docs | branding |
| 04b | Electron installer на GH | windows-x64 / linux-x64 unsigned preview | G-P0-03 | electron-installer workflow | desktop-distribution |
| 04c | Smoke install/update/uninstall | только потом `claimed` | G-P0-03 | VM smoke | checklist |
| 05a | Линейка extension | IDE `ai-hub` 0.5.4 как поддерживаемый клиент | G-P1-01 | contract + npm test | api-matrix |
| 05b | VSIX | package + install | VSIX | package smoke | README extension |
| 05c | Lifecycle Runtime из IDE | detect/start с согласием | G-P1-06 | process test | local-ai-pointer |
| 06 | Release automation | preview GitHub Release, checksums, EN/RU notes | G-P1-07 | release path | release notes |
| 07 | Локальные artifacts | VSIX + installer + SHA-256 в `artifacts/` | G-P0-03 | checksum | artifacts README |
| 08 | Deployment kit | staging, секреты не печатать | kit | dry-run | deploy kit |
| 09 | Staging + acceptance | после ручной установки IDE | E2E | live acceptance | final report |

## Правила

1. Не ослаблять CI ради зелёного статуса.
2. Не называть сборку Stable без подписи, если политика этого требует.
3. Overlay ZIP не является desktop installer.
4. Factory и IDE extension остаются разными, пока владелец не решит иначе.
5. После каждой итерации обновлять `PROGRESS.md`.

## Вне scope до решения владельца

Branch protection, macOS/ARM, ротация production secrets, DNS, destructive migrations, токены Open VSX, сертификаты Authenticode/notarization.
