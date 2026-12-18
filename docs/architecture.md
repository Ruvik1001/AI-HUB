# Architecture

AI Hub Factory is a **modular monolith**: one Compose stack per hub instance, Python packages for domain boundaries, separate processes only where needed (API, worker, bot, web, LiteLLM).

## High-level

```mermaid
flowchart TB
  subgraph factory [Factory_Git_Repo]
    code[apps_packages_deploy]
    templates[instances_templates]
    ansible[ansible_playbooks]
  end

  subgraph localMachine [User_Machine]
    vscode[VSCode_Extension]
    localMcp[Local_Workspace_MCP]
    localCode[Local_Project_Files]
  end

  subgraph instance [One_Hub_Instance]
    web[Next.js_Web]
    api[FastAPI_API]
    worker[ARQ_Worker]
    tg[aiogram_Bot]
    litellm[LiteLLM_Gateway]
    pg[(PostgreSQL_pgvector)]
    redis[(Redis)]
    mcp[MCP_manager_experimental]
  end

  factory -->|"install.sh / ansible"| instance
  vscode -->|"HTTPS_API_minimal_context"| api
  localMcp --> localCode
  vscode --> localMcp
  api -->|"tool_call_via_user_session"| localMcp
  web --> api
  tg --> api
  api --> litellm
  api --> pg
  api --> redis
  worker --> pg
  worker --> redis
  worker --> litellm
  api --> mcp
  worker --> mcp
```

![Architecture overview](assets/architecture.svg)

## Isolation

```mermaid
flowchart LR
  subgraph hubA [Hub_A_Compose]
    pgA[(Postgres_A)]
    redisA[(Redis_A)]
  end
  subgraph hubB [Hub_B_Compose]
    pgB[(Postgres_B)]
    redisB[(Redis_B)]
  end
  user1[User_1] --> hubA
  user2[User_2] --> hubA
  owner[Dedicated_Owner] --> hubB
```

![Instance isolation](assets/isolation.svg)

| Level | Mechanism |
|---|---|
| Hub instance | Separate Compose project, volumes, `.env`, ports |
| Shared users | `tenant_id` = hub + user; repository filters / RLS |
| Dedicated | `HUB_MODE=dedicated`, single owner |
| Secrets | `instances/<id>/secrets.env` — never in Git |
| Local code | Stays on user machine; Hub gets minimal context only |

## Packages

| Package | Responsibility |
|---|---|
| `core` | config, db, auth, tenancy, audit |
| `llm` | LiteLLM client, tiers, budgets, usage |
| `memory` | memory items + Working Profile |
| `mcp_manager` | servers/grants/invoke API; STDIO runtime opt-in (`experimental`) |
| `skills` / `agents` | catalogs, tools (web/http/docs/ssh/local), playbooks |
| `projects` / `tasks` | project modes + task FSM |
| `channels` | web ↔ telegram ↔ vscode continuum |
| `privacy` | redaction, path allowlists |
| `voice` | STT/TTS |

## API layout (`apps/api`)

Not a mono-file. Thin entry + domain routers + services:

```
apps/api/src/ai_hub_api/
  main.py              # entry: create_app()
  factory.py           # lifespan, middleware, router includes
  state.py             # shared catalogs / link codes
  deps.py / schemas.py
  services/
    chat.py            # orchestration (tools, prefs, continuum)
    text_safety.py
  routers/
    health.py auth.py agents.py chat.py
    memory.py projects.py tasks.py mcp.py
    operator.py usage.py secrets.py
    telegram.py devices.py
```

See also: [request-flow.md](request-flow.md), [agents.md](agents.md), [deploy.md](deploy.md), [privacy.md](privacy.md), [cost.md](cost.md). Russian: [architecture.ru.md](architecture.ru.md).
