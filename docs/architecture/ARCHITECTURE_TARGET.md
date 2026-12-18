# Architecture target (Prompt 15)

Canonical target for Hub boundaries and deployability. Product domain planes: [TARGET_ARCHITECTURE.md](../engineering/TARGET_ARCHITECTURE.md). Ownership: [MODULE_OWNERSHIP.md](MODULE_OWNERSHIP.md).

## Constraint

**Modular monolith** with process split — not a microservices rewrite. Extract a process/service only for independent scaling, security boundary, release cadence, or failure isolation ([SERVICE_EXTRACTION.md](SERVICE_EXTRACTION.md)).

## Runtime topology

```mermaid
flowchart LR
  subgraph edge [Edge]
    Web[Web UI]
    Bot[Telegram bot]
  end
  subgraph control [Control plane]
    API[API FastAPI stateless]
  end
  subgraph data [Shared durable state]
    PG[(PostgreSQL dedicated hub DB)]
    Redis[(Redis queue / leases)]
    Files[Object / hub-files volume]
  end
  subgraph workers [Worker pools same image]
    WA[agent]
    WT[tools / MCP]
    WC[coding sandbox]
    WF[artifact]
    WI[integrations]
    WS[scheduler]
  end
  Web --> API
  Bot --> API
  API --> PG
  API --> Redis
  API --> Files
  WA --> PG
  WA --> Redis
  WT --> Redis
  WC --> Redis
  WF --> Files
  WI --> PG
  WS --> Redis
```

| Pool (`AIHUB_WORKER_ROLE`) | Scaling knob | Security note |
|----------------------------|--------------|---------------|
| `all` | single-host default | Dev / small team |
| `agent` | horizontal | No Docker socket |
| `tools` | horizontal | MCP/tool jobs |
| `coding` | dedicated host | Sandbox/Docker **opt-in**; never on API |
| `artifact` | CPU/RAM heavy | LibreOffice image |
| `integrations` | horizontal | Webhook/sync |
| `scheduler` | 1–2 replicas | Outbox / lease recovery |

API is **stateless**. Persistent state: DB, object/files, queue. Cross-process: outbox/inbox + versioned envelopes ([ADR-004](ADRs/ADR-004-api-event-versioning.md)) — no in-memory coupling between API and workers.

## Tenancy

- **Default:** database per self-hosted hub (`HUB_MODE=dedicated`).
- Shared multi-tenant only if Prompt 02 RLS/role gates are proven — see [TENANT_ISOLATION.md](../security/TENANT_ISOLATION.md).

## Package graph

Enforced by `scripts/check_architecture.py` / `ALLOWED_EDGES`. Domain packages must not cycle. Integrations may depend on Tasks; Tasks must not import Integrations (handlers registered at process start).

## Docker socket

Compose files **do not** mount `/var/run/docker.sock` on API. Coding sandbox uses Docker only when `AIHUB_SANDBOX_ENABLED=1` on a **coding** worker (profile `coding-sandbox`).
