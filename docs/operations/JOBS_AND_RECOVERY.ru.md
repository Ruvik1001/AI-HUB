# Устойчивые задачи и восстановление

Postgres — **источник истины** для долгих работ. Redis/ARQ доставляет работу; потеря Redis не должна терять подтверждённое состояние задачи.

## Машина состояний

```text
pending → queued → running → completed
                 ↘ retry ↗
                 ↘ failed | dead_letter | cancelled | expired
waiting_confirmation → queued | cancelled
```

Терминальные: `completed`, `failed`, `cancelled`, `expired`, `dead_letter`.

Поля lease (`lease_owner`, `lease_until`) плюс зеркальный checkpoint JSON поддерживают claim/heartbeat. Устаревший RUNNING (истёк lease) → `retry` через reconciliation с повторной постановкой в outbox, чтобы задачи не оставались «на обочине».

## Claim / lease

1. Воркер захватывает задачу через `SELECT … FOR UPDATE`.
2. Heartbeat продлевает `lease_until`.
3. Падение после claim: lease истекает → другой воркер перехватывает.
4. Падение после побочного эффекта: ключ **inbox** должен быть подтверждён до того, как эффект считается новым; дубликаты возвращают прежний результат.

## Идемпотентность

| Поверхность | Ключ | Поведение при дубликате |
| --- | --- | --- |
| Создание задачи / команды | `tasks.idempotency_key` (на hub) | Вернуть существующую строку |
| Webhooks / побочные эффекты | `task_inbox` | Вернуть сохранённый результат; без повторного применения |
| Доставка ARQ | claim прерывается для COMPLETED / активного lease | Без двойного выполнения |

## Отмена

- Не running → сразу `cancelled`.
- Running → `cancel_requested` + `cancel_mode=best_effort|hard`; воркер проверяет до/после handler.
- Если провайдер не может отменить во время вызова, состояние остаётся устойчивым; в результате фиксируется `cancel_propagation=best_effort`.

## Повтор

- Классификация через `ai_hub_tasks.errors` (429/5xx/timeout → retryable; validation/policy → terminal).
- Экспоненциальный backoff + полный jitter (`next_run_at`), лимит попыток → `dead_letter` на разбор оператором.
- Опционально `deadline_at` → `expired`.

## Outbox

Строки `task_outbox` пишутся в той же транзакции БД, что и смена статуса (`task.enqueue`, `task.created`). Dispatcher публикует в ARQ; неопубликованные строки вычищаются cron `recover_stale_tasks`.

## Параллелизм и справедливость

- Лимиты running на hub и глобально (`AIHUB_TASK_TENANT_CONCURRENCY`, `AIHUB_TASK_GLOBAL_CONCURRENCY`).
- Справедливый выбор чередует hub; метрики возраста очереди в payload reconciliation.

## Плавное завершение

`on_shutdown` воркера: остановить приём (`SHUTDOWN`), дождаться in-flight, иначе дождаться истечения lease.

## Operator API

- `GET /api/v1/tasks/ops/reconciliation` (owner/admin) — зависшие, истёкшие lease, dead letters, метрики.

## Runbook (кратко)

| Симптом | Действие |
| --- | --- |
| Задачи застряли в RUNNING | Проверить heartbeat воркера; подождать TTL lease или запустить reconciliation cron |
| RETRY без прогресса | Убедиться, что Redis/ARQ работают; cron отправляет outbox |
| Dead letter | Изучить `dead_letter_reason`; исправить payload; вручную поставить в очередь |
| Дубликат webhook | Проверить ключ inbox; ожидать тот же результат, без второго эффекта |
| Flood от арендатора | Снизить concurrency; fair scheduler всё равно обслуживает другие hub |

## Пробелы в памяти (известные)

Пока только в процессе (не GA durable): fallback VS Code `local_jobs` в память при недоступности Redis, некоторые симуляции ops incident, OAuth state, fallback approval в память. В production предпочитать пути Redis/DB.