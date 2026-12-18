# PROGRESS — Prompt 06 (Устойчивые jobs / workflows / state machine)

| Поле | Значение |
|------|----------|
| Дата (UTC) | 2026-12-18 |
| Промпт | PROMPT 06 — durable jobs |
| Статус | **DONE_WITH_LIMITATIONS** |
| Live Compose kill/restart + Redis blip | **NOT RUN** |
| Push | не выполнялся (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; 00–06 uncommitted) |

## Сделано

Единый job envelope, центральные переходы, Postgres SoT + outbox/inbox, lease/heartbeat/fencing, retry/DLQ/replay, durable approval, UI diagnostics + runbooks, unit-тесты; PG/Redis live — skip честно.

## Тесты

`pytest` jobs/faults/recovery: **29 passed, 2 skipped** (PG/ARQ unavailable). Staging kill/restart: **NOT RUN**.

## Ограничения

G-07 partial: код готов, live ARQ drill нет. Exactly-once для внешних side effects невозможно — inbox обязателен.

## Далее

Prompt **07**.
