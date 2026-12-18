# Data ownership

| Domain | Owner package / process | Tables (logical) | Others may |
|--------|-------------------------|------------------|------------|
| Identity / hub / audit | `ai_hub_core` + API | users, hubs, audit | read via API |
| Tasks / jobs | `ai_hub_tasks` + workers | tasks, outbox, inbox | API enqueue only |
| MCP grants/servers | `ai_hub_mcp_manager` | mcp_* | API routers |
| Integrations | `ai_hub_integrations` | integration_* | workers handlers |
| Artifacts metadata | artifact_factory + API | artifact_* | workers render |
| Ops incidents | `ai_hub_ops` | incidents | API |
| Conversations | channels / API | conversations, messages | — |

**Runtime DB role:** `aihub_app` (no superuser). Migrations use admin URL.  
RLS: missing `app.hub_id` → fail closed on app role.

Russian: [DATA_OWNERSHIP.ru.md](DATA_OWNERSHIP.ru.md).
