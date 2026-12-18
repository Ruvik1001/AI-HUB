# Durable jobs and recovery

Postgres is the **source of truth** for long-running work. Redis/ARQ delivers work; losing Redis must not lose confirmed task state.

## Job envelope (`schema_version=1`)

Every durable job projects a unified envelope (API `envelope` + columns):

| Field | Meaning |
| --- | --- |
| `job_id` | Task UUID |
| `tenant_id` / `hub_id` | Tenant scope |
| `project_id` | Optional project |
| `kind` | Handler/kind label |
| `schema_version` | Envelope version (`1`) |
| `idempotency_key` | Create/command dedup per hub |
| `correlation_id` | Trace across hops |
| `created_by` | User id |
| `requested_capabilities` | Capability hints in checkpoint |
| `payload_ref` | `sha256:` of redacted payload (secrets stripped) |
| `state` | Public state (see below) |
| `attempt` / `max_attempts` | Retry budget |
| `lease` / `fencing_token` | Claim ownership + stale-worker fence |
| timestamps | `created_at` / `updated_at` / `next_run_at` |

Payload is typed by handler, **bounded** (`MAX_PAYLOAD_BYTES`), and **redacted** in API/checkpoint storage for secret keys.

## State machine

```text
pending → queued → running → completed
                 ↘ scheduled | retry (UI: retrying)
                 ↘ waiting_approval → queued (after confirm)
                 ↘ failed | dead_letter | cancelled | expired
waiting_confirmation → queued | cancelled
```

Engine statuses include `retry` and `scheduled`; UI `public_state` aliases:

- `retry` + future `next_run_at` → **scheduled**
- `retry` due now → **retrying**
- `waiting_confirmation` → **waiting_approval**

Transitions are enforced centrally via `ai_hub_tasks.state_machine.assert_transition`. Terminal: `completed`, `failed`, `cancelled`, `expired`, `dead_letter`.

## Guarantees

| Guarantee | Mechanism |
| --- | --- |
| Postgres SoT | Task row + checkpoint; broker is delivery only |
| Outbox | `task_outbox` same TX as status changes; dispatcher → ARQ |
| Inbox | `task_inbox` for idempotent side-effect acks |
| Claim / lease | `FOR UPDATE` + `lease_owner` / `lease_until` + heartbeat |
| Fencing | `fencing_token` increments on claim; stale execute/heartbeat rejected |
| At-least-once | Duplicate ARQ delivery safe if handlers use inbox / idempotency |
| Exactly-once | **Impossible** across external side effects; document + reconcile |
| Retry | Classified errors, exponential backoff + jitter, max attempts → DLQ |
| Cancel | Cooperative `cancel_requested`; best-effort to model/tool/process |
| Approval | Durable `waiting_approval` checkpoint; no side effect until confirm |
| Fairness | Per-hub/global concurrency caps; fair pick across tenants |
| Recovery | Lease expiry → retry + outbox; unpublished outbox drained by cron |

## Exactly-once: where it is impossible

1. External HTTP / provider calls without an idempotency key at the provider.
2. Non-transactional filesystem or container side effects.
3. Dual-write: DB commit succeeded, broker publish failed (outbox repairs delivery; consumer may still see duplicates).
4. Dual-write reverse: publish before consumer ack — inbox / claim short-circuit prevents double apply.

Handlers **must** be idempotent or use `begin_side_effect` / `ack_side_effect`.

## Operator APIs

- `GET /api/v1/tasks` / `{id}` — `public_state`, `envelope`, `diagnostics` (hints, fence, correlation).
- `GET /api/v1/tasks/ops/reconciliation` (owner/admin) — stuck, expired leases, dead letters, metrics.
- `POST /api/v1/tasks/{id}/replay` (owner/admin) — `dead_letter` → `queued` + outbox (safe only if handler idempotent).
- `POST …/confirm` — resolve `waiting_approval` / `waiting_confirmation`.
- `POST …/cancel` | `/resume` | `/run`.

UI (`/tasks`) shows queued / running / waiting approval / retrying / failed / dead_letter with actionable diagnostics and DLQ replay.

## Runbook — stuck tasks and safe replay

| Symptom | Action |
| --- | --- |
| Stuck `running` | Check worker heartbeat; wait lease TTL or run reconciliation |
| `retry` / `scheduled` no progress | Redis/ARQ + outbox dispatcher; cron `recover_stale_tasks` |
| `dead_letter` | Inspect `dead_letter_reason` + diagnostics; fix payload; `POST …/replay` |
| Duplicate delivery | Inbox key returns prior result; no second side effect |
| Stale worker after reclaim | Fencing token mismatch — ignore; new owner continues |
| Partial failure (`ok:false` on completed) | Treat as invariant violation; do not report success |
| Tenant flood | Lower `AIHUB_TASK_TENANT_CONCURRENCY`; fair scheduler still serves others |
| Approval gate | Confirm in UI/API; do not `/resume` without approval |

## Config

| Env | Role |
| --- | --- |
| `AIHUB_TASK_LEASE_SEC` | Lease TTL (default 120) |
| `AIHUB_TASK_MAX_ATTEMPTS` | Attempt cap (default 5) |
| `AIHUB_TASK_TENANT_CONCURRENCY` / `AIHUB_TASK_GLOBAL_CONCURRENCY` | Caps |
| `AIHUB_SKIP_ARQ` | Dev/CI: enqueue reports failure honestly; task stays queued in PG |
| `AIHUB_ALLOW_INLINE_TASKS` | Dev-only inline claim+execute |

## Migration

Apply Alembic through `0010_job_envelope` (project/kind/schema_version/correlation_id/fencing_token).

## Known limitations

- Live Compose kill/restart + Redis blip drills: implement harness; gate **NOT RUN** until staging evidence.
- Some product surfaces still use process-local fallbacks (VS Code `local_jobs` memory, some ops sims) — prefer Redis/DB in production.
