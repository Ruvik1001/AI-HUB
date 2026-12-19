# Service extraction rule

Do **not** create a repository/service solely because a module is large.

## Extract when (and only when)

| Driver | Example in Hub |
|--------|----------------|
| Independent scaling | `artifact` workers vs API |
| Security boundary | coding sandbox / Docker away from public API |
| Release cadence | (none yet — same image digest) |
| Failure isolation | scheduler vs agent pools |

## Do not extract for

- “Looks like a microservice”
- Package line count alone
- Premature Kafka/K8s/Temporal

## Current process contracts

| Process | Image target | Owns | Talks via |
|---------|--------------|------|-----------|
| API | `Dockerfile.runtime` → api | HTTP, authz, enqueue | PG, Redis, files; MCP via gateway when `AIHUB_MCP_EXECUTION=remote` |
| MCP Gateway | mcp-gateway | Untrusted STDIO/HTTP MCP sessions | PG (RLS), Redis optional |
| Worker (role-scoped) | worker / artifact | Job execution | PG, Redis, files; optional HTTP `:8081` |
| Migrate | migrate | Schema DDL | PG admin URL |
| Bot | bot | Telegram | API HTTP |
| Web | Dockerfile.web | UI | API HTTP |

Catalog with honesty statuses: [../project-execution/SERVICE_CATALOG.md](../project-execution/SERVICE_CATALOG.md).

Operational ownership: platform ops owns Compose/Ansible; domain packages owned per [MODULE_OWNERSHIP.md](MODULE_OWNERSHIP.md).
