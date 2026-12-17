# AI Hub Factory

**English** | [Русский](README.ru.md)

Self-hosted AI Hub for small teams (~5). Shared or Dedicated instances, niche agents, Cursor-like session modes, cost-first model routing, and a privacy-first VS Code bridge.

## Why

Replace five Cursor Pro seats (~$20×5) with controlled pay-per-token usage: hard budgets, cheap models by default, strong models only when needed.

## Features

- **Dedicated / Shared** hubs from one codebase
- **40+ niche agents** with auto-router and Multitask pipelines
- **Session modes:** Plan / Ask / Agent / Debug / Multitask
- **Working Profile** — durable work style that survives sessions
- **Web + Telegram + VS Code** conversation continuum
- **MCP Manager** (catalog/grants; invoke still stub), skills catalog, Projects/Tasks APIs (worker execution not wired yet)
- **Operator Mode** (owner-only) for authorized security testing
- **Secrets onboarding wizard** — no DevOps required to get keys in
- **Usage dashboard** with CSV/JSON export

## Stack

FastAPI · Next.js · aiogram · LiteLLM · PostgreSQL/pgvector · Redis/ARQ · Docker Compose

## Quick start

```bash
# Prerequisites: Docker, Docker Compose, Git
cp -r instances/_template instances/dev
cp instances/dev/secrets.env.example instances/dev/secrets.env
# Edit instances/dev/hub.yaml and secrets.env

./deploy/scripts/install.sh --instance dev
curl http://localhost:8000/health
```

Open Web UI at http://localhost:3000 (after web service is up).

See [docs/deploy.md](docs/deploy.md) and [docs/cost.md](docs/cost.md) for keys, budgets, and team setup.

## Repository layout

```
apps/          # api, web, worker, bot, vscode-extension, local-bridge
packages/      # core, llm, memory, agents, mcp_manager, …
deploy/        # Docker, install/update scripts, Ansible
instances/     # per-hub config (_template only in git)
docs/          # architecture, deploy, agents, privacy, cost
tests/
```

## License

[MIT](LICENSE)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).
