# API & event contracts

## Sync API

- Version prefix: `/api/v1/...`
- Breaking changes: new version path or expand/contract fields; deprecation window documented in release notes
- Responses: Pydantic schemas in `apps/api` — **not** ORM models on the wire

## Async events / jobs

Envelope: `ai_hub_core.contracts.EventEnvelope`

| Field | Required | Notes |
|-------|----------|-------|
| event_id | yes | UUID |
| event_type | yes | e.g. `task.enqueue` |
| schema_version | yes | major compatibility |
| tenant_id | yes | hub_id |
| trace_id | no | W3C-ish correlation |
| idempotency_key | recommended | outbox/inbox |
| payload | yes | JSON object, no ORM |

Compatibility: `assert_compatible(producer, consumer_min)` — same major only.

## Outbox

`task_outbox` owned by Tasks; producers write via `ai_hub_tasks` helpers; workers dispatch to ARQ.

## Backwards compatibility tests

`tests/test_architecture_boundaries.py` covers envelope round-trip and major-version guards.
