# Service boundaries

| Unit | Owns writes | May call | Must not |
|------|-------------|----------|----------|
| API | Auth, chat, HTTP intake | Task enqueue, LLM, MCP lib (until Stage C) | Docker socket; free-form host shell in prod |
| Worker role `*` | Task execution for allowed handlers | PG with RLS GUC; Redis enqueue | Cross-role exclusive handlers |
| Scheduler | Lease recovery, outbox drain | PG/Redis | User-facing HTTP |
| Bot | Telegram I/O | API HTTP | Direct PG |
| Web | UI | API HTTP | Secrets of providers |
| Migrate | DDL | Admin DB URL | Application traffic |

Data ownership detail: [DATA_OWNERSHIP.md](DATA_OWNERSHIP.md).  
Import edges: `packages/core/.../architecture/deps.py`.

Russian: [SERVICE_BOUNDARIES.ru.md](SERVICE_BOUNDARIES.ru.md).
