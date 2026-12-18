# ADR-001: Modular monolith with logical boundaries first

- **Status:** Accepted
- **Date:** 2026-12-18
- **Relates:** `docs/engineering/ADR/001-modular-monolith.md`, `01_REPOSITORIES_AND_SUBSYSTEMS.md`

## Context

Team size and product surface do not justify distributed microservices. Premature repo/service split increases CI, contract, and on-call cost.

## Decision

Keep one monorepo and shared deployable image family. Enforce **logical** domain packages, public facades, ports, and process roles. Do not create microservices or new Git repos for domain packages in this phase.

## Alternatives

1. Microservices now — rejected (ops overhead, unstable contracts).
2. Single unstructured app — rejected (blocks extraction later).
3. Many Git repos — rejected until Stage B criteria.

## Consequences

- Dependency lint + ownership docs are mandatory.
- Extraction roadmap exists but is criteria-gated.

## Security impact

Clear ownership reduces accidental cross-tenant SQL and unauthorized module reach.

## Migration plan

Facades + lint first; gradual DTO hardening; worker roles before separate images.

## Revisit triggers

- Independent team owning a domain with different release cadence
- Security isolation requiring separate hosts (MCP STDIO)
- Sustained SLO breach that process scale-out cannot fix
