# Operator first-run (no developer required)

Use the Web **Setup** wizard (`/setup`) after creating the first admin account on Home.

## Checklist (matches UI)

1. **Admin account** — Register/sign in on `/`
2. **Instance / hub** — Confirm `/health` shows `status` + `hub_id`
3. **Provider** — Set provider keys in host `secrets.env` / env (UI format-check does **not** persist keys)
4. **Model test** — Open Chat and send a ping when capabilities say Chat `ready` (or lab `LLM_MOCK=1`)
5. **Budgets** — Review `/usage`; hard stops are server-side
6. **Storage / queue** — Redis + worker for durable Tasks
7. **Integrations** — Optional; OAuth connect UI limited — API/docs for new connections
8. **Backup** — `deploy/scripts/backup.sh`; restore drill may be NOT RUN
9. **Security** — Users invite, MCP grants, sandbox/operator policy under Settings + Tools

## Truthfulness

- Feature badges come from `GET /api/v1/product/capabilities`
- `config_required` / `beta` / `experimental` / `disabled` are not interchangeable with `ready`
- Secrets test endpoint is a **format stub** (`live_connect: false`)

## Docs

- [features.md](../features.md)
- [CAPACITY_AND_LOAD.md](../operations/CAPACITY_AND_LOAD.md)
- Deploy scripts under `deploy/`
