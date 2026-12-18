# ADR-006: Cross-cutting policy ports

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

Authorization, audit, cost limits, and timeouts were scattered (FastAPI deps, ad-hoc writes).

## Decision

Introduce `AuthzPort`, `AuditPort`, `CostLimitPort`, `TimeoutPort` in `ai_hub_core.ports` with null/SQL/role adapters. Domain code accepts ports; entrypoints wire adapters.

## Alternatives

1. Keep FastAPI `Depends` as the only policy surface — rejected for workers.
2. Heavy policy engine product — out of scope.

## Consequences

MCP grant authz remains specialized in `mcp_manager`; hub-wide role checks use `AuthzPort`.

## Security impact

LLM cannot be an AuthzPort implementation; authority stays in adapters.

## Migration plan

New code paths inject ports; legacy call sites migrate opportunistically.

## Revisit triggers

- Central OPA/Cedar engine
- Per-project quota enforcement productization
