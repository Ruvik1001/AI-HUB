# C4 — Containers (logical / process)

One image family; processes scale independently via commands/`AIHUB_WORKER_ROLE`. No microservices required yet.

```mermaid
flowchart TB
  subgraph Clients
    WEB[apps/web]
    IDE[vscode-extension]
    BOT[apps/bot]
  end

  subgraph Hub["AI-HUB deployable unit"]
    API[apps/api — Control plane]
    W_AGENT[worker role=agent]
    W_ART[worker role=artifact]
    W_INT[worker role=integrations]
    W_SCHED[worker role=scheduler]
  end

  PG[(PostgreSQL SoT)]
  REDIS[(Redis / ARQ)]
  FILES[Hub file storage]

  WEB --> API
  IDE --> API
  BOT --> API
  API --> PG
  API --> REDIS
  W_AGENT --> PG
  W_AGENT --> REDIS
  W_ART --> PG
  W_ART --> REDIS
  W_ART --> FILES
  W_INT --> PG
  W_INT --> REDIS
  W_SCHED --> PG
  W_SCHED --> REDIS
```

| Process | Entrypoint | Scales on |
|---------|------------|-----------|
| API | `uvicorn ai_hub_api...` | HTTP RPS, auth |
| Worker all | `arq ai_hub_worker.main.WorkerSettings` | Dev / single node |
| Worker agent | `AIHUB_WORKER_ROLE=agent` | Long agent runs |
| Worker artifact | `AIHUB_WORKER_ROLE=artifact` | CPU/RAM LibreOffice |
| Worker integrations | `AIHUB_WORKER_ROLE=integrations` | Webhook bursts |
| Scheduler | `AIHUB_WORKER_ROLE=scheduler` | Cron/outbox only |

Packages are **libraries**, not containers.
