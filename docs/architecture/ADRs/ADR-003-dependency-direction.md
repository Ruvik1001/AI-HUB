# ADR-003: Dependency direction and package matrix

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

`ai_hub_llm` previously imported `ai_hub_agents.tool_parse`, coupling Model Gateway to Agent Runtime.

## Decision

- Domain → no FastAPI/provider SDK.
- Application/entrypoints compose packages.
- Adapters implement ports in core.
- Explicit `ALLOWED_EDGES`; CI fails on violations.
- Shared tool markup lives in `ai_hub_core.tool_markup`.

## Alternatives

1. Allow any package-to-package import — rejected.
2. Full hexagonal rewrite in one PR — rejected (risk).

## Consequences

Vertical slices move shared code downward (to core) rather than sideways.

## Security impact

Prevents policy modules from depending on LLM packages (authority inversion).

## Migration plan

Matrix starts with current graph; tighten over time (SQLAlchemy out of domain).

## Revisit triggers

- New domain package
- Need for `ai_hub_contracts` shared package across languages
