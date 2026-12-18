# Runbook: stuck / orphaned jobs

## Detect

```bash
# API (owner/admin JWT)
curl -s -H "Authorization: Bearer $TOKEN" \
  "$API/api/v1/tasks/ops/reconciliation" | jq .
```

Look for `anomalies.expired_lease`, `stuck_running`, `dead_letters`, `long_queued`.

## Mitigate

1. Confirm workers are up (`aihub:worker:heartbeat` in Redis; process health).
2. Wait one lease period (`AIHUB_TASK_LEASE_SEC`, default 120s) — reclaim is automatic on next claim/cron.
3. Cron `recover_stale_tasks` every 5 minutes: expired → RETRY + outbox enqueue.
4. For dead letters: fix input, create new task with new idempotency key, or reset status to `queued` after review.
5. If outbox lag grows: check Redis; rows remain durable until published.

## Do not

- Delete RUNNING rows without audit.
- Blindly re-run handlers with `resume_safe=false` / pending side effects.
