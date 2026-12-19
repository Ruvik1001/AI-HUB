# Production subsystems

Target topology for dedicated Hub + clients. Hub Compose is the control plane. Local Runtime, PC bridge, and computer-use MCP stay on the workstation.

```mermaid
flowchart TB
  subgraph clients [Clients]
    IDE[AI_HUB_IDE]
    Ext[VSCode_Extension]
    Web[Web_UI]
    Bot[Telegram_Bot]
  end

  subgraph workstation [User_PC]
    Bridge[PC_Bridge_FS_exec]
    Runtime[Local_Runtime_loopback]
    CuMCP[Computer_use_MCP_opt_in]
  end

  subgraph server [Hub_server_Compose]
    API[api]
    Worker[worker]
    MCP[mcp_gateway]
    PG[(postgres_pgvector)]
    Redis[(redis)]
    WebC[web_optional]
    BotC[bot_optional]
    Migrate[migrate_oneshot]
  end

  IDE --> API
  Ext --> API
  Web --> API
  Bot --> API
  IDE --> Runtime
  Ext --> Bridge
  Ext --> CuMCP
  Bridge --> API
  Runtime --> API
  API --> PG
  API --> Redis
  API --> MCP
  Worker --> PG
  Worker --> Redis
  Worker --> API
  WebC --> API
  BotC --> API
  Migrate --> PG
```

## Surfaces

| Surface | Functions |
|---------|-----------|
| AI-HUB IDE | Hub chat webview, Setup Wizard, diagnostics, Local AI Manager, Runtime detect/start, local model catalog/download, BYO provider settings, task wait/monitor |
| VS Code extension | Same Hub chat and PC bridge as IDE; can run on stock VS Code / Cursor-compatible hosts |
| Web | Chat, projects, tasks, operator models, per-user providers, paired nodes, usage |
| Telegram | Chat, usage, operator commands, approvals. Does not store BYO API keys |
| Local Runtime | Loopback `127.0.0.1:8741`: catalog, install, GGUF import, pairing, local inference, optional prompt translation |
| PC bridge | Filesystem + typed exec on the workstation, Hub wait via poll/`wait_result` |
| Computer-use MCP | Opt-in screenshot/click/type/key/window on the user machine. Default off. Consent, allowlist, audit |

## Hub Compose services

| Service | Role |
|---------|------|
| `postgres` | Primary store + pgvector |
| `redis` | Queue, heartbeats, leases |
| `migrate` | One-shot Alembic |
| `mcp-gateway` | MCP transport for granted servers |
| `api` | HTTPS control plane, JWT, policy |
| `worker` | Durable jobs, Redis heartbeat |
| `web` | Optional profile |
| `bot` | Optional profile |

Local Runtime is **not** a Compose service.

## Wait and monitor

- `POST /api/v1/chat` remains a blocking request for a single model turn.
- Durable jobs: create → enqueue → `GET /api/v1/tasks/{id}`.
- **wait**: `POST /api/v1/tasks/{id}/wait?timeout=` blocks the caller until terminal state or timeout.
- **monitor**: create returns `job_id` immediately; `GET /api/v1/tasks/{id}/events` streams status.

API workers do not hold a request for the full runtime of a workstation script. The job lives on worker/device; the API only waits or subscribes.

## Trust

- Hub never treats LLM/MCP output as authority.
- BYO provider secrets live in the server-side vault, not in the extension or bot.
- LAN / self-hosted OpenAI-compatible URLs require explicit user consent. Cloud metadata IPs stay blocked.
- Computer-use never runs inside the API process.
