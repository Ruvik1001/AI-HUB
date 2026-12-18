# Service extraction roadmap

**Policy:** stay modular monolith until criteria in `01_REPOSITORIES_AND_SUBSYSTEMS.md` §6 hold. This roadmap describes **when**, not a mandate to split now.

## Stage 0 — logical boundaries (this prompt)

- Package facades + dependency lint
- Worker roles in one image
- Documented data ownership
- Versioned event envelope

## Stage 1 — process scale-out (still one repo / one image)

Extract **deployments** only:

| Process | Trigger to scale out |
|---------|----------------------|
| Artifact worker | LibreOffice CPU/RAM saturates API or agent pool |
| Scheduler | Outbox lag / lease recovery needs dedicated capacity |
| Agent pool | Queue age SLO breach while API healthy |
| Integrations | Webhook burst isolation from chat latency |

## Stage 2 — security isolation process

| Process | Trigger |
|---------|---------|
| Tool / MCP execution gateway | Untrusted STDIO needs separate host/network; blast radius |

May still share DB with restricted DB roles.

## Stage 3 — independent service (last)

Only when **stable contracts** + independent release cadence + measured need:

- Separate deployable with own OpenAPI/AsyncAPI
- Own schema or explicit anti-corruption layer
- No cross-DB table reads

Candidates (not scheduled): Artifact render service, MCP sandbox host, public SDK packages (`ai-hub-sdk-*` repos — Stage B in repos doc).

## Non-goals

- Kafka / Temporal / K8s-only “because enterprise”
- New Git repos for each package
- Splitting Identity tables across services early
