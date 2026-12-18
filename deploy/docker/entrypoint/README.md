# Process entrypoints

Runtime images use `CMD` selected by Dockerfile target (`api`, `worker`, `artifact`, `bot`, `migrate`).
Worker process type is further selected with `AIHUB_WORKER_ROLE` (see `docs/architecture/PROCESS_ENTRYPOINTS.md`).

| Process | Image target | Command |
|---------|--------------|---------|
| API | `api` | `uvicorn ai_hub_api.main:app …` |
| Agent / tools / integrations / scheduler workers | `worker` | `arq ai_hub_worker.main.WorkerSettings` |
| Artifact worker | `artifact` | same ARQ + LibreOffice |
| Bot | `bot` | `python -m ai_hub_bot.main` |
| Migrate | `migrate` | `python -m ai_hub_core migrate` |
