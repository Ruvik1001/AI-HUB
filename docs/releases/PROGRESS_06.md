# PROGRESS — Prompt 06 (Durable jobs / workflows / state machine)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | `tmp/prompts/06_HUB_DURABLE_JOBS.md` (PROMPT 06) |
| Status | **DONE_WITH_LIMITATIONS** |
| Live Compose kill/restart + Redis blip | **NOT RUN** |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–06 uncommitted) |

## Scope

Unified job envelope, central legal transitions, Postgres SoT + outbox/inbox, lease/heartbeat/fencing, at-least-once + idempotent handlers, retry/DLQ/replay, cooperative cancel, durable approval, fairness caps, UI diagnostics, runbooks, tests with real PG when available.

## Findings

| Item | Result |
|------|--------|
| G-07 durable jobs | **Partial** — code/unit PASS; live ARQ kill/restart **NOT RUN** |
| Silent success on partial failure | Mitigated — diagnostics flag `ok:false` on completed; handlers must return honest `ok` |
| Exactly-once E2E | Documented impossible for external side effects; inbox required |

## Implemented

### Envelope & SM
- `packages/tasks/.../envelope.py` — JobEnvelope, redact/bound/`payload_ref`, `public_state`, diagnostics
- `state_machine.py` — `scheduled`, `waiting_approval`, central `assert_transition` / CLAIMABLE
- Alembic `0010_job_envelope` — project/kind/schema_version/correlation_id/fencing_token
- Task model columns synced

### Runtime
- Create path: envelope fields, bounded/redacted payload, outbox `task.created`
- Claim: lease + fencing token bump; heartbeat/release/execute fence checks
- Retry → `scheduled` when backoff delayed; DLQ at max attempts
- `replay_dead_letter`; durable `needs_approval` → `waiting_approval` + confirm
- Handler `approval_gate`

### API / UI
- `_task_public`: envelope + diagnostics + public_state; secrets redacted
- `POST /api/v1/tasks/{id}/replay` (owner/admin)
- TaskCreate: project/kind/correlation/capabilities/max_attempts
- Web `/tasks`: public states, diagnostics, Approve, Replay DLQ

### Docs
- `JOBS_AND_RECOVERY.md` (+ru) — guarantees, exactly-once limits, runbook
- Matrix row 7 + G-07 honesty updated

## Tests

| Command | Result |
|---------|--------|
| `python -m pytest tests/test_jobs_durable_faults.py tests/test_jobs_redis_pg_evidence.py tests/test_jobs_pg_lease.py tests/test_claim_recovery.py tests/test_task_recovery.py -q` | **29 passed, 2 skipped** |
| Skipped | `test_jobs_pg_lease` PG unreachable; Redis ARQ live gate (`AIHUB_SKIP_ARQ`) |
| Staging compose kill mid-task / rolling restart | **NOT RUN** |

## Security impact

- Payloads redacted in API; secrets not stored in checkpoint when known keys present
- Fencing prevents stale worker success after reclaim
- DLQ replay audited; requires owner/admin

## Migration / rollout

1. `alembic upgrade` through `0010_job_envelope`
2. Deploy API + worker together (fence column required)
3. Keep outbox dispatcher / reconciliation cron healthy
4. Operators: use `/tasks` diagnostics + reconciliation; replay only after idempotent fix

## Known limitations

- Default CI still `AIHUB_SKIP_ARQ=1` — broker evidence unit-level + optional PG
- Live Redis/ARQ crash drills and multi-node rolling restart: harness present, evidence **NOT RUN**
- Process-local fallbacks elsewhere (VS Code local_jobs memory, some ops sims) unchanged

## Next

Prompt **07** (coding agent). Optional: Compose job that fails CI only when Redis present and kill/restart drill fails.
