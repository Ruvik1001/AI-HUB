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

Roles `all` / `integrations` / `coding` **fail closed** if `ai_hub_integrations` cannot be imported (`package_requirements.py`).

Optional worker HTTP health: `AIHUB_WORKER_HEALTH_PORT` (Compose full profile uses `8081`).

## Other process entrypoints

| Process | Command | Notes |
|---------|---------|-------|
| API | `uvicorn ai_hub_api.main:app` | Control plane |
| MCP Gateway | `uvicorn ai_hub_mcp_gateway.main:app --port 8011` | Isolated MCP failure domain |
| Bot | `python -m ai_hub_bot.main` | HTTP client of API |
| Migrate | `python -m ai_hub_core migrate` | One-shot |

Coding sandbox Docker is **never** required on the API container. Prefer MCP execution via gateway (`AIHUB_MCP_EXECUTION=remote`).
