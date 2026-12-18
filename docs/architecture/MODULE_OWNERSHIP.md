# Module ownership & public interfaces

Aligned with `01_REPOSITORIES_AND_SUBSYSTEMS.md` and package facades (`*/api.py`).

| Domain | Package | Public facade | Owns (data) | Must not own |
|--------|---------|---------------|-------------|--------------|
| Identity & Access | `ai_hub_core` | `ai_hub_core.api` | users, sessions/JWT, roles | conversation state |
| Audit | `ai_hub_core` | `AuditPort` / `SqlAuditAdapter` | audit_logs | task status truth |
| Observability | `ai_hub_core.observability` | metrics/tracing helpers | telemetry only | business decisions |
| Projects | `ai_hub_projects` | `ai_hub_projects.api` | projects | tool execution |
| Conversations | `ai_hub_channels` | `ai_hub_channels.api` | conversations, messages | external side effects |
| Agent Runtime | `ai_hub_agents` | `ai_hub_agents.api` | agent catalog, native tool policy helpers | provider credentials |
| Model Gateway | `ai_hub_llm` | `ai_hub_llm.api` | usage_records, routing | project authz |
| Tools / Policy | `ai_hub_agents` + MCP grants | approvals + `McpManager.tool_allowed` | grant decisions at invoke | business workflows |
| MCP | `ai_hub_mcp_manager` | `ai_hub_mcp_manager.api` | mcp_servers, grants, runtime | tenant-wide auth bypass |
| Skills | `ai_hub_skills` | `ai_hub_skills.api` | manifests / pins (files) | permission expansion |
| Tasks | `ai_hub_tasks` | `ai_hub_tasks.api` | tasks, outbox, inbox | opaque in-memory-only state |
| Artifacts | `ai_hub_artifact_factory` | `ai_hub_artifact_factory.api` | artifact files + QA reports | chat transport |
| Integrations | `ai_hub_integrations` | `ai_hub_integrations.api` | connector state | core authz SoT |
| Memory | `ai_hub_memory` | `ai_hub_memory.api` | memories, dialog summaries | secrets storage |
| Ops | `ai_hub_ops` | package exports | incident schemas | replacing audit |

## Ports (cross-cutting)

Defined in `ai_hub_core.ports`:

- `AuthzPort` / `Principal` / `AuthzDecision`
- `AuditPort` / `AuditRecord`
- `CostLimitPort` / `CostDecision`
- `TimeoutPort` / `TimeoutBudget`

Adapters live in `ai_hub_core.adapters`. Domain packages depend on ports, not FastAPI.

## Dependency direction

```
apps/* (entrypoints) → package facades → (ports) ← adapters
                      ↘ domain peers only per ALLOWED_EDGES
```

Enforced by `scripts/check_architecture.py` and `tests/test_architecture_boundaries.py`.

## Forbidden patterns

1. Import another package’s internals (prefer `*.api`).
2. SQL against tables you do not own (`architecture.data_ownership`).
3. Domain package importing FastAPI / ARQ / provider SDKs.
4. Cycles between domain packages (e.g. llm ↔ agents) — broken by moving tool markup to `ai_hub_core.tool_markup`.
