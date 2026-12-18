# Устойчивые задачи и восстановление

Postgres — **источник истины** для долгих работ. Redis/ARQ доставляет работу; потеря Redis не должна терять подтверждённое состояние задачи.

## Job envelope (`schema_version=1`)

Единый конверт задачи (API `envelope` + колонки): `job_id`, `tenant_id`/`hub_id`, `project_id`, `kind`, `schema_version`, `idempotency_key`, `correlation_id`, `created_by`, `requested_capabilities`, `payload_ref`, `state`, `attempt`, `lease`/`fencing_token`, timestamps.

Payload типизирован handler’ом, ограничен по размеру и **редактируется** (секреты не в API/checkpoint).

## Машина состояний

```text
pending → queued → running → completed
                 ↘ scheduled | retry (UI: retrying)
                 ↘ waiting_approval → queued (после confirm)
                 ↘ failed | dead_letter | cancelled | expired
waiting_confirmation → queued | cancelled
```

Переходы централизованы в `assert_transition`. UI-алиасы: `retry`+будущий `next_run_at` → **scheduled**; иначе **retrying**; `waiting_confirmation` → **waiting_approval**.

## Гарантии

- SoT в Postgres; брокер — только доставка.
- Transactional outbox/inbox.
- Claim через lease + heartbeat + fencing token против устаревшего воркера.
- At-least-once + идемпотентные handlers; **exactly-once невозможно** для внешних side effects.
- Retry: backoff+jitter, классификация ошибок, max attempts → DLQ + `POST …/replay`.
- Отмена кооперативная (`cancel_requested`).
- Durable approval checkpoint — без повторного side effect после рестарта без идемпотентности.
- Fairness / concurrency caps / квоты.

## Exactly-once: где невозможно

Внешние HTTP без ключа идемпотентности у провайдера; ФС/контейнеры вне TX; dual-write DB↔broker. Используйте inbox и идемпотентные handlers.

## Operator API / UI

- Список/деталь: `public_state`, `envelope`, `diagnostics`.
- Reconciliation (owner/admin), replay DLQ, confirm approval, cancel/resume/run.
- UI `/tasks`: queued / running / waiting approval / retrying / failed / dead_letter + подсказки.

## Runbook

| Симптом | Действие |
| --- | --- |
| Stuck running | Heartbeat / TTL lease / reconciliation |
| retry без прогресса | Redis/ARQ + outbox dispatcher |
| dead_letter | Причина → fix → `POST …/replay` |
| Stale worker | Fencing mismatch — игнорировать |
| Approval | Confirm; не resume в обход |

## Миграция

Alembic до `0010_job_envelope`.

## Ограничения

Live Compose kill/restart и Redis blip drill — harness есть; gate **NOT RUN** без staging evidence.
