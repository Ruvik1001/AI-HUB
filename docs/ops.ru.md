# Операции и инциденты

Основа круглосуточной поддержки: приём телеметрии → единый Incident → triage по evidence → **только allowlisted** remediation (L0–L4).

Пакет: `packages/ops`. Миграция: Alembic `0005`. Подробности EN: [ops.md](ops.md).

**Статус: beta.** Инциденты и delivery fingerprint в PostgreSQL; hydrate после restart. Live Sentry/Alertmanager и multi-proc chaos — **NOT RUN**.

## Уровни действий

- **L0** — только диагностика  
- **L1** — обратимые runbooks из allowlist  
- **L2** — PR в изолированной ветке (без merge)  
- **L3/L4** — deploy / destructive / IAM / secrets — human approval (`POST …/approve`)  

Произвольный shell/SSH в production моделью **запрещён**. Policy вне модели. Kill switch: `AIHUB_OPS_KILL_SWITCH` или API.

## API (кратко)

`/api/v1/ops/runbooks`, `/incidents`, `/incidents/{id}/approve`, `/kill-switch`, `/simulate`, `/webhooks/{source}?hub_id=` (durable dedup).

Симуляции: transient 5xx, bad deploy, DB down, dependency timeout, noisy alert, duplicate webhook, missing telemetry, failed rollback.
