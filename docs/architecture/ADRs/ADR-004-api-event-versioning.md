# ADR-004: API/event versioning and compatibility

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

Workers, outbox, and future process split need a stable envelope without ORM leakage.

## Decision

- HTTP: `/api/v1` + expand/contract.
- Events: `EventEnvelope` with `schema_version` major compatibility.
- Breaking major bump only with dual-publish window.

## Alternatives

1. Unversioned Redis payloads — rejected.
2. Protobuf/Avro now — deferred until multi-language consumers exist.

## Consequences

Contract tests guard major mismatches; payload must be JSON-serializable DTOs.

## Security impact

No secrets in envelopes; scrub via observability helpers.

## Migration plan

New producers emit `schema_version=1`; consumers call `assert_compatible`.

## Revisit triggers

- External SDK consumers
- Multi-region event bus
