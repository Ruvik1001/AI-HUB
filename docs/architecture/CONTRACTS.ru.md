# Контракты API и событий

## Синхронный API

- Префикс версии: `/api/v1/...`
- Критические изменения: новый путь версии или expand/contract полей; окно deprecation документируется в release notes
- Ответы: схемы Pydantic в `apps/api` — **не** ORM-модели в wire-формате

## Асинхронные события / задачи

Конверт: `ai_hub_core.contracts.EventEnvelope`

| Поле | Обязательно | Примечания |
|------|-------------|------------|
| event_id | да | UUID |
| event_type | да | напр. `task.enqueue` |
| schema_version | да | совместимость по major |
| tenant_id | да | hub_id |
| trace_id | нет | корреляция в духе W3C |
| idempotency_key | рекомендуется | outbox/inbox |
| payload | да | JSON-объект, без ORM |

Совместимость: `assert_compatible(producer, consumer_min)` — только одинаковый major.

## Outbox

`task_outbox` принадлежит Tasks; продюсеры пишут через хелперы `ai_hub_tasks`; worker’ы диспатчат в ARQ.

## Тесты обратной совместимости

`tests/test_architecture_boundaries.py` покрывает round-trip конверта и проверки major-версии.