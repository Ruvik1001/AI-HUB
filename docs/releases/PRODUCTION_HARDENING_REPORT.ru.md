# Отчёт по production hardening

| Поле | Значение |
|-------|--------|
| Дата (UTC) | 2026-12-18 |
| Baseline HEAD (до работ) | `05a06c7` (Prompt 15 RC) |
| Фокус | P0 RLS fail-closed + app role; backup crypto; worker GUC; docs |
| Local Docker | **Недоступен** в этом прогоне (движок не запущен / Desktop отсутствует) |
| CI Postgres | Использовался для RLS suite после push |

## Исходное состояние

- Политики RLS **fail-open**, когда `app.hub_id` не задан (`OR … IS NULL`) — SF-01 / R-03.
- API/worker подключались как bootstrap superuser `aihub` → **RLS обходился** даже с FORCE.
- Worker `run_task` не задавал `app.hub_id`.
- Backup имел checksum meta, но optional encryption / retention неполные.
- Рекомендация Prompt 15: `READY_FOR_LIMITED_BETA`.

## Найденные проблемы (подтверждено в коде)

1. Fail-open обход RLS через NULL в 0002/0004/0005.
2. Superuser DB role для runtime-трафика.
3. Worker без RLS GUC; reconciliation предполагала кросс-hub видимость.
4. Пути seed/migrate требуют разделения admin vs app role.
5. Шифрование backup не first-class; RPO/RTO локально не измерены (Docker down).

## Исправления в этом прогоне

| Изменение | Модули |
|--------|---------|
| Миграция `0008_rls_fail_closed` | `packages/core/alembic/versions/0008_*.py` |
| Хелперы `ai_hub_core.rls` | `packages/core/src/ai_hub_core/rls.py` |
| API deps + seed задают GUC | `apps/api/.../deps.py`, `factory.py` |
| Worker задаёт GUC + reconcile по hub | `apps/worker/.../main.py` |
| Compose `aihub_app` + init script | `deploy/docker/docker-compose.yml`, `postgres/init-app-role.sh` |
| `ensure_app_db_role.sh` | `deploy/scripts/` |
| Backup Fernet + retention | `backup_crypto.py`, `backup.sh` |
| Postgres RLS tests + CI step | `tests/test_rls_*.py`, `.github/workflows/ci.yml` |
| Docs | `TENANT_ISOLATION`, `BACKUP_RESTORE`, `DISASTER_RECOVERY`, `INCIDENT_RESPONSE`, `MCP_SECURITY`, `PRODUCTION_READINESS` |

## Запущенные тесты (этот host)

| Команда | Результат |
|---------|--------|
| `pytest tests/test_rls_fail_closed_policy.py tests/test_backup_crypto.py` | **PASS** |
| `pytest -m "not postgres and not libreoffice"` | **296 passed, 1 skipped, 7 deselected** |
| Live `test_rls_postgres` | **SKIPPED** (нет достижимого aihub_app Postgres локально; Docker engine down) |
| Compose up / restore_drill | **NOT RUN** локально — compose job в CI остаётся путём доказательств |

## Остаточные риски / долг

- P1+: GitHub real PR workflow, LibreOffice visual QA, load smoke, IDE signing — не завершены в этом прогоне.
- Существующие установки должны выполнить `0008` + `ensure_app_db_role` + переключить `DATABASE_URL` на `aihub_app`.
- Prod/scale compose могут ещё ссылаться на `aihub` до follow-up.
- Согласованность backup object-storage не автоматизирована.

## Статус (на основе доказательств)

**`READY FOR LIMITED BETA`**

Не повышен до single-tenant production на этом host, потому что restore drill / Compose здесь не выполнялись. После зелёного CI по RLS suite + restore_drill job операторы могут считать **single-tenant dedicated DB** кандидатом на internal production при завершённом backup drill на своей инфраструктуре.

**Не** `READY FOR MULTI-TENANT PRODUCTION`, пока shared-DB ops везде не используют `aihub_app` и chaos/pool tests не зелёные на staging.