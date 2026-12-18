# ADR-005: Worker role entrypoints in one image

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

Repos doc suggests worker-agent / worker-artifact / scheduler apps. Duplicating handler code would violate DRY and DoD.

## Decision

One `ai-hub-worker` package; `AIHUB_WORKER_ROLE` filters ARQ functions and cron. Handlers remain in `ai_hub_tasks`.

## Alternatives

1. Separate packages per worker — deferred until image size/security requires.
2. Single unfiltered worker forever — insufficient for Stage 1 scale-out.

## Consequences

Ops can scale artifact workers independently without new repos.

## Security impact

Scheduler-only nodes can avoid loading heavy render deps later (future image trim).

## Migration plan

Roles documented; Compose profiles optional next.

## Revisit triggers

- Artifact image must exclude LLM SDKs
- Distinct IAM for integration webhooks
