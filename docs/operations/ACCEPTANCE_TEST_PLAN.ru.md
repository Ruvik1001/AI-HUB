# План приёмочных тестов

**Русский** | [English](ACCEPTANCE_TEST_PLAN.md)

Перечислены только заявленные pilot-поверхности. Живые вызовы провайдеров, платежи и исходящая почта — только sandbox/test tenants.

| Функция | Ожидание | Автотест | Ручной / E2E | Credentials | Безопасный режим | Приёмка | Результат |
|---------|----------|-----------|--------------|-------------|------------------|---------|-----------|
| API liveness | `/livez` 200 без зависимостей | `tests/test_readyz_production.py` | curl после деплоя | нет | local/dev | 200 | CI unit |
| API readiness | prod `/readyz` нужны БД+Redis+worker | тот же + compose smoke | curl после старта worker | нет | disposable compose | 200 только с heartbeat | см. smoke evidence |
| Auth / RBAC | login + RLS fail-closed | `test_auth_rls_postgres.py` | owner login | seed/test user | test tenant | 401 без токена | CI |
| Jobs / worker | enqueue и heartbeat | live ARQ CI | одна задача | нет | `LLM_MOCK=1` | задача завершается | CI |
| MCP | remote gateway; API жив при падении MCP | isolation tests | список серверов | grants | mock/stdio allowlist | API `/livez` после остановки MCP | unit; live kill здесь NOT RUN |
| Artifacts | create/download | structural tests | один artifact | owner | без клиентских файлов | download совпадает | CI subset |
| Integrations | draft PR только после approval | connector unit | sandbox GitHub | sandbox token позже | без реального merge | только draft | в этом kit не live |
| Audit | строки audit на login/write | auth tests | просмотр audit | owner | test hub | строка есть | CI subset |
| Notifications | документированные каналы | unit | только sandbox | позже | без массовой рассылки | нет реальной рассылки | NOT RUN |
| Local Runtime | loopback manager | local-ai CI | Local AI Manager | нет | скачивание моделей не требуется | UI открывается; runtime может отсутствовать | smoke Prompt 07 |
| IDE extension | установка/активация VSIX | packaging CI | изолированный профиль VS Code | локальный test Hub | sqlite/dev API | diagnostics ok | Prompt 07 |
| Install / update | `/readyz` после compose | install script + smoke | staging позже | учётка деплоя позже | disposable | `/readyz` ok | CI compose smoke PASS на `9b51956`; local Compose smoke NOT RUN |
| Backup / restore | dump + drill | CI restore drill | staging restore позже | escrow ключа backup | disposable | drill PASS; полный schema restore не заявлен | CI marker drill |
| Failure recovery | стоп Redis → `/readyz` 503; `/livez` 200 | readyz tests | стоп Redis на staging | нет | staging | fail closed | unit |

Production deployment и Prompt 09 вне scope до отдельной авторизации.
