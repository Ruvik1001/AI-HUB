# Release notes — 0.2.0-pilot

Generated from `CHANGELOG.md`. Review before publishing.

Compatibility: `docs/releases/COMPATIBILITY_MATRIX.md`
Migrations: `docs/operations/MIGRATIONS.md`
Supply chain: `docs/releases/SUPPLY_CHAIN.md`

Pilot tag corresponding to `GET /api/v1/product/capabilities` → `version: "0.2.0-pilot"`.

- Modular monolith: FastAPI API, ARQ worker, Next.js web, aiogram bot, VS Code extension `0.5.1`
- Hub-scoped auth (`hub_id`), JWT, budgets, structured SSH / Operator Mode
- MCP SDK v2 path in chat when grants exist (**beta**, not GA)
- Postgres Alembic migrations through `0005` (ops tables)
