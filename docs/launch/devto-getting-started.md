# Dev.to draft — Build log: standing up AI Hub Factory locally

> Draft. No fake benchmarks. Update repo links before publishing.

## Title

I stood up a self-hosted team AI hub (FastAPI + Compose) — here’s the honest build log

## Body

### Why

I wanted one place for chat, light coding assistance, docs, and ops for a tiny team — **self-hosted**, with budgets and without pretending MCP/tools are magically safe.

### Stack (as implemented)

- API: FastAPI modular monolith  
- Worker: ARQ + Redis  
- DB: PostgreSQL (Alembic)  
- Web: Next.js  
- Optional: Telegram bot, VS Code extension, MCP (**beta**)

Not claimed: pgvector-powered RAG out of the box, LiteLLM Python package everywhere, multi-tenant SaaS.

### Quickstart (verify on a clean machine)

```bash
git clone <YOUR_REPO>
cd AI-HUB
cp -r instances/_template instances/dev
cp instances/dev/secrets.env.example instances/dev/secrets.env
# edit hub.yaml + provider keys in secrets.env

./deploy/scripts/install.sh --instance dev
curl -s http://localhost:8000/health
curl -s http://localhost:8000/livez
curl -s http://localhost:8000/readyz
```

If health is degraded, fix DB/Redis first — `/health` checks those, not “all product myths”.

### Prove demos without theater

```bash
uv sync --all-packages
uv run python scripts/demo_scenarios.py --all
```

That runs real pytest modules for MCP chat, integrations, artifacts, ops incidents — see `docs/demo/README.md`.

### What surprised me

1. Product honesty endpoint (`/api/v1/product/capabilities`) is more trustworthy than README adjectives.  
2. Backup is `pg_dump` via `deploy/scripts/backup.sh`; restore needs `CONFIRM=YES` — not a mystery tarball.  
3. Ops remediation refuses free-form shell; allowlisted runbooks only.

### Limitations I will not hide

- MCP is **beta**  
- Streaming chat is not GA  
- RLS worker gap tracked as TD-001  
- Performance numbers: not published (see `docs/engineering/PERFORMANCE_BASELINE.md`)

### Feedback welcome

Issues/discussions on the repo. Security: `SECURITY.md` only.

### Tags

`opensource`, `fastapi`, `selfhosted`, `ai`, `devops`
