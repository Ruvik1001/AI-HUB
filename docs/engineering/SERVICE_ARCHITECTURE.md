# Service architecture (target + current)

Canonical audit: [SERVICE_ARCHITECTURE_AUDIT.md](SERVICE_ARCHITECTURE_AUDIT.md).  
Process map: [../architecture/PROCESS_ENTRYPOINTS.md](../architecture/PROCESS_ENTRYPOINTS.md).  
Target topology: [../architecture/ARCHITECTURE_TARGET.md](../architecture/ARCHITECTURE_TARGET.md).

## Principle

**Monorepo + process isolation**, not a microservice zoo. Extract a process when you need independent scale, security boundary, or failure domain.

## Control plane

- **API** — FastAPI, ideally horizontally replicated; durable state in Postgres/Redis/files only.
- **MCP Gateway** — separate process (`apps/mcp-gateway`) for untrusted STDIO/HTTP MCP when `AIHUB_MCP_EXECUTION=remote`.
- **Web / Bot / IDE** — clients; Bot talks HTTP to API only.

Catalog: [../project-execution/SERVICE_CATALOG.md](../project-execution/SERVICE_CATALOG.md).

## Execution plane (worker pools, same image family)

| Role | Responsibility |
|------|----------------|
| `agent` | General / chat-adjacent jobs |
| `tools` | MCP/tool-prefixed jobs |
| `artifact` | Render/QA |
| `coding` | Sandbox / draft-PR |
| `integrations` | Connector sync |
| `scheduler` | Outbox + lease recovery |

Role↔handler enforcement: `ai_hub_worker.roles.handler_allowed` + peek-before-claim in `run_task`.

## Shared infrastructure

PostgreSQL (dedicated Hub DB default), Redis (broker + ephemeral), object/files volume.

## Libraries (not services)

`ai_hub_llm`, `ai_hub_skills`, `ai_hub_memory`, `ai_hub_core` contracts/resilience — imported by apps; no separate containers unless Stage C+ criteria met.

Russian: [SERVICE_ARCHITECTURE.ru.md](SERVICE_ARCHITECTURE.ru.md).
