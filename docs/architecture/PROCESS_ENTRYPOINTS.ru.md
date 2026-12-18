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

Точка входа API по-прежнему `apps/api` (FastAPI). Bot: `apps/bot`.