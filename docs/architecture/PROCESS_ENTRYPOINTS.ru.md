# Карта точек входа процессов

Один Docker/Python-образ; разные команды / env. **Бизнес-логика не дублируется.**

| Роль | Env | ARQ functions | Cron | Типичные обработчики |
|------|-----|---------------|------|----------------------|
| `all` | default | `run_task`, `extract_memory`, `recover_stale_tasks` | да | всё |
| `agent` | `AIHUB_WORKER_ROLE=agent` | `run_task`, `extract_memory` | нет | agent/chat/mcp/tool |
| `artifact` | `AIHUB_WORKER_ROLE=artifact` | `run_task` | нет | `artifact.*`, `render.*` |
| `integrations` | `AIHUB_WORKER_ROLE=integrations` | `run_task` | нет | `integration.*`, `webhook.*` |
| `scheduler` | `AIHUB_WORKER_ROLE=scheduler` | `recover_stale_tasks` | да | N/A |
| `tools` | `AIHUB_WORKER_ROLE=tools` | `run_task` | нет | `mcp.*`, `tool.*`, `ssh.*` |

Реализация: `apps/worker/src/ai_hub_worker/roles.py` + `main.WorkerSettings`.

Роли `all` / `integrations` / `coding` падают при старте, если нельзя импортировать `ai_hub_integrations`.

Опциональный HTTP health worker: `AIHUB_WORKER_HEALTH_PORT` (в Compose full — `8081`).

| Процесс | Команда | Примечание |
|---------|---------|------------|
| API | `uvicorn ai_hub_api.main:app` | Control plane |
| MCP Gateway | `uvicorn ai_hub_mcp_gateway.main:app --port 8011` | Изолированный MCP |
| Bot | `python -m ai_hub_bot.main` | HTTP-клиент API |

Канон: [PROCESS_ENTRYPOINTS.md](PROCESS_ENTRYPOINTS.md).