# Process entrypoint map

Same Docker/Python image; different commands / env. **No duplicated business logic.**

| Role | Env | ARQ functions | Cron | Typical handlers |
|------|-----|---------------|------|------------------|
| `all` | default | `run_task`, `extract_memory`, `recover_stale_tasks` | yes | everything |
| `agent` | `AIHUB_WORKER_ROLE=agent` | `run_task`, `extract_memory` | no | agent/chat/mcp/tool |
| `artifact` | `AIHUB_WORKER_ROLE=artifact` | `run_task` | no | `artifact.*`, `render.*` |
| `integrations` | `AIHUB_WORKER_ROLE=integrations` | `run_task` | no | `integration.*`, `webhook.*` |
| `scheduler` | `AIHUB_WORKER_ROLE=scheduler` | `recover_stale_tasks` | yes | N/A |
| `tools` | `AIHUB_WORKER_ROLE=tools` | `run_task` | no | `mcp.*`, `tool.*`, `ssh.*` |
| `coding` | `AIHUB_WORKER_ROLE=coding` | `run_task` | no | `github_issue_draft_pr`, `coding.*` |

Implementation: `apps/worker/src/ai_hub_worker/roles.py` + `main.WorkerSettings`.

API entrypoint remains `apps/api` (FastAPI). Bot: `apps/bot`. Coding sandbox Docker is **never** required on the API container.
