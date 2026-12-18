# Durable jobs and recovery

Postgres is the **source of truth** for long-running work. Redis/ARQ delivers work; losing Redis must not lose confirmed task state.

## State machine

```text
pending → queued → running → completed
                 ↘ retry ↗
                 ↘ failed | dead_letter | cancelled | expired
waiting_confirmation → queued | cancelled
```

Terminal: `completed`, `failed`, `cancelled`, `expired`, `dead_letter`.

Lease fields (`lease_owner`, `lease_until`) plus mirrored checkpoint JSON support claim/heartbeat. Stale RUNNING (lease expired) → `retry` via reconciliation, with outbox re-enqueue so jobs are not stranded.

## Claim / lease

1. Worker claims with `SELECT … FOR UPDATE`.
2. Heartbeat renews `lease_until`.
3. Crash after claim: lease expires → another worker reclaims.
4. Crash after side effect: **inbox** key must be ack’d before treating effect as new; duplicates return prior result.

## Idempotency

| Surface | Key | Duplicate behavior |
| --- | --- | --- |
| Task create / commands | `tasks.idempotency_key` (per hub) | Return existing row |
| Webhooks / side effects | `task_inbox` | Return stored result; no second apply |
| ARQ delivery | claim short-circuits COMPLETED / live lease | No double execute |

## Cancel

- Not running → immediate `cancelled`.
- Running → `cancel_requested` + `cancel_mode=best_effort|hard`; worker checks before/after handler.
- If provider cannot cancel mid-call, state remains durable; result records `cancel_propagation=best_effort`.

## Retry

- Classified via `ai_hub_tasks.errors` (429/5xx/timeout → retryable; validation/policy → terminal).
- Exponential backoff + full jitter (`next_run_at`), attempt cap → `dead_letter` for operator review.
- Optional `deadline_at` → `expired`.

## Outbox

`task_outbox` rows are written in the same DB transaction as status changes (`task.enqueue`, `task.created`). Dispatcher publishes to ARQ; unpublished rows are drained by `recover_stale_tasks` cron.

## Concurrency & fairness

- Per-hub and global running limits (`AIHUB_TASK_TENANT_CONCURRENCY`, `AIHUB_TASK_GLOBAL_CONCURRENCY`).
- Fair pick interleaves hubs; queue age metrics in reconciliation payload.

## Graceful shutdown

Worker `on_shutdown`: stop intake (`SHUTDOWN`), drain in-flight, else wait for lease expiry.

## Operator APIs

- `GET /api/v1/tasks/ops/reconciliation` (owner/admin) — stuck, expired leases, dead letters, metrics.

## Runbook (short)

| Symptom | Action |
| --- | --- |
| Tasks stuck RUNNING | Check worker heartbeat; wait lease TTL or run reconciliation cron |
| RETRY but no progress | Ensure Redis/ARQ up; cron dispatches outbox |
| Dead letter | Inspect `dead_letter_reason`; fix payload; re-queue manually |
| Duplicate webhook | Confirm inbox key; expect same result, no second side effect |
| Tenant flood | Lower concurrency; fair scheduler still serves other hubs |

## In-memory gaps (known)

Still process-local (not GA durable): VS Code `local_jobs` memory fallback when Redis down, some ops incident sims, OAuth state, approval memory fallback. Prefer Redis/DB paths in production.
