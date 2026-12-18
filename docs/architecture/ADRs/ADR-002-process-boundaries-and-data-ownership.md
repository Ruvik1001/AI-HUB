# ADR-002: Process boundaries and data ownership

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

Need independent scaling of agent vs artifact vs scheduler work without rewriting business logic or splitting databases prematurely.

## Decision

- **Processes** = entrypoint filters (`AIHUB_WORKER_ROLE`) + API/bot apps.
- **Data ownership** = one package owns each table set; others call facades.
- Single PostgreSQL cluster OK with documented owners; RLS remains defense-in-depth.

## Alternatives

1. Schema-per-service now — deferred until Stage 3.
2. Shared unrestricted SQL across packages — rejected.

## Consequences

`TABLE_OWNERS` + Task/MCP facades are the access path. Cross-module raw SQL is a lint/debt item.

## Security impact

Limits blast radius of buggy queries; prepares least-privilege DB roles later.

## Migration plan

Document owners; fix violators when found; add DB roles in deploy profiles later.

## Revisit triggers

- Need for separate DB credentials per process
- Regulatory isolation of audit/memory data
