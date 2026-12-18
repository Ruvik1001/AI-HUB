# Operations

## Day-2

- Prefer `deploy/scripts/update.sh --instance <id>` after pulling/releasing images  
- Watch `GET /livez`, `/readyz`, `/health` and container logs (`api`, `worker`, `bot`, `web`)  
- Budgets: Web Usage + `/usage` in Telegram for owners  
- Backups: `deploy/scripts/backup.sh` (Postgres `pg_dump` → `.sql.gz`) **plus** offline copy of `secrets.env` / `hub.yaml`  
- Restore: `CONFIRM=YES ./deploy/scripts/restore.sh <dump.sql.gz>` — destructive; see [deploy.md](deploy.md)  

## Release checklist (short)

1. CI green on `main` (python, web, vscode-extension, compose)  
2. Migrations applied (`Alembic`)  
3. `/readyz` + `/health` OK on staging/prod  
4. Bot polling / Web reachable when those profiles are enabled  
5. No secrets in the release artifact  
6. Feature matrix / CHANGELOG updated — full SOP: [engineering/RELEASE.md](engineering/RELEASE.md)  

## Incident notes

- Hub lock: Telegram `/lock` / `/unlock` (owner)  
- Abort runaway requests: `/abort <id|all>`  
- Ops kill switch: `AIHUB_OPS_KILL_SWITCH=1` or `POST /api/v1/ops/kill-switch`  
- Rotate leaked API keys in `secrets.env` and recreate API/bot containers  
