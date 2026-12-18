# Передача в эксплуатацию — RC 2026-12-18

Аудитория: on-call / операторы платформы, принимающие hub **limited beta**. Полный индекс: [RUNBOOK_INDEX.md](../operations/RUNBOOK_INDEX.md).

## Что вы запускаете

| Компонент | Repo / path | Примечания |
|-----------|-------------|--------|
| API / worker / migrate / artifact / bot / web | профили Compose `AI-HUB` | Non-root images; migrate one-shot |
| IDE overlay | сосед `AI-HUB-IDE` под `AI-HUB-COMPONENTS` | Отдельный cadence релизов |
| Extension | Bundled в IDE или `extensions/ai-hub` | JWT в SecretStorage |

## Чеклист day-0 (limited beta)

1. Выделенный Postgres **на hub** (или принять риск SF-01 письменно).
2. Задайте secrets через `deploy/scripts/secrets_wizard.py` / `secrets.env` — не коммитьте.
3. `AIHUB_AUTO_MIGRATE=0` на API в prod-like compose; migrate job один раз.
4. Подтвердите `/livez` + `/readyz` + login + один mock/real chat.
5. MCP STDIO: держите production sandbox; не монтируйте docker.sock в API.
6. Сделайте backup **до** любого upgrade (`backup.sh`); запланируйте restore drill до обещаний durability.
7. Укажите IDE `aihub.apiUrl` на этот hub; используйте bundled extension (публикация Open VSX в ожидании).

## Health и observability

| Endpoint | Назначение |
|----------|-----|
| `GET /livez` | Процесс поднят |
| `GET /readyz` | Зависимости |
| `GET /health` | Снимок для оператора + honesty fields |
| `GET /metrics` | Prometheus |
| `GET /api/v1/observability/snapshot` | Отладка с фокусом на trace |

SLO narrative: [OBSERVABILITY_AND_SLO.md](../operations/OBSERVABILITY_AND_SLO.md).

## Точки входа при инцидентах

| Симптом | Runbook |
|---------|---------|
| API 5xx | [runbooks/api-5xx.md](../operations/runbooks/api-5xx.md) |
| Зависшие jobs | [runbooks/stuck-jobs.md](../operations/runbooks/stuck-jobs.md) |
| MCP unhealthy | [runbooks/mcp-server-unhealthy.md](../operations/runbooks/mcp-server-unhealthy.md) |
| Сбой renderer | [runbooks/renderer-failure.md](../operations/runbooks/renderer-failure.md) |
| Rate limit провайдера | [runbooks/provider-rate-limit.md](../operations/runbooks/provider-rate-limit.md) |

Kill switch / ops ceilings: [JOBS_AND_RECOVERY.md](../operations/JOBS_AND_RECOVERY.md) + docs пакета ops.

## Upgrade / rollback (кратко)

1. Backup БД + secrets offline.
2. Продвигайте **immutable image digests** со staging (не «latest»).
3. Migrate один раз → roll API/workers → 15m health gate.
4. Container rollback = предыдущие digests; schema rollback = restore dump (потеря данных после backup).

Подробности: [UPGRADE_AND_ROLLBACK.md](../operations/UPGRADE_AND_ROLLBACK.md), [RELEASE_CHECKLIST.md](../operations/RELEASE_CHECKLIST.md).

## Backup / restore

```bash
./deploy/scripts/backup.sh <instance> ./backups
# drill:
./deploy/scripts/restore_drill.sh   # или CONFIRM=YES ./deploy/scripts/restore.sh <dump>
```

**Не** смешивайте путь archive `install.sh --restore` с `pg_dump` из `backup.sh`.

**Статус RC:** скрипты есть; **drill НЕ ЗАПУЩЕН** — без обязательства RPO/RTO.

## IDE / gallery ops

- Gallery: только Open VSX ([AI-HUB-IDE docs/extensions.md](https://github.com/Ruvik1001/AI-HUB-IDE/blob/main/docs/extensions.md)).
- Updates: preview/unsigned до `UPDATE_SIGNING_KEY_PEM`; никогда беззвучного promote в stable.
- Версии Platform и IDE закрепляются **независимо** — см. [COMPATIBILITY_MATRIX.ru.md](COMPATIBILITY_MATRIX.ru.md).

## Контакты по безопасности

- Platform: repo `SECURITY.ru.md` / GitHub advisory на `Ruvik1001/AI-HUB`
- Дистрибуция IDE: SECURITY.md `Ruvik1001/AI-HUB-IDE`
- Дефекты upstream Code-OSS: Microsoft vscode SECURITY для закреплённого SHA

## Подпись при передаче (шаблон)

| Роль | Имя | Дата | Примечания |
|------|------|------|-------|
| Engineering | | | RC docs прочитаны |
| Ops | | | Выделенная БД подтверждена; drill запланирован |
| Security | | | Принятие SF-01 зафиксировано |