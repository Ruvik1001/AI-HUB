# Runbook: зависшие / осиротевшие задачи

## Обнаружение

```bash
# API (owner/admin JWT)
curl -s -H "Authorization: Bearer $TOKEN" \
  "$API/api/v1/tasks/ops/reconciliation" | jq .
```

Искать `anomalies.expired_lease`, `stuck_running`, `dead_letters`, `long_queued`.

## Mitigate

1. Убедиться, что воркеры работают (`aihub:worker:heartbeat` в Redis; health процесса).
2. Подождать один период lease (`AIHUB_TASK_LEASE_SEC`, по умолчанию 120s) — reclaim автоматически при следующем claim/cron.
3. Cron `recover_stale_tasks` каждые 5 минут: expired → RETRY + постановка в outbox.
4. Для dead letters: исправить вход, создать новую задачу с новым idempotency key или сбросить статус в `queued` после ревью.
5. Если растёт lag outbox: проверить Redis; строки остаются устойчивыми до публикации.

## Не делать

- Удалять строки RUNNING без аудита.
- Слепо перезапускать handlers с `resume_safe=false` / pending side effects.