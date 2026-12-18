# Operations

## Day-2

- Prefer `deploy/scripts/update.sh --instance <id>` after pulling/releasing images  
- Watch `GET /health` and container logs (`api`, `bot`, `web`)  
- Budgets: Web Usage + `/usage` in Telegram for owners  
- Backups: archive instance `data/`, volumes, and `secrets.env` regularly  

## Release checklist (short)

1. CI green on `main`  
2. Migrations applied (`Alembic`)  
3. Health OK on staging/prod  
4. Bot polling / Web reachable  
5. No secrets in the release artifact  

## Incident notes

- Hub lock: Telegram `/lock` / `/unlock` (owner)  
- Abort runaway requests: `/abort <id|all>`  
- Rotate leaked API keys in `secrets.env` and recreate API/bot containers  
