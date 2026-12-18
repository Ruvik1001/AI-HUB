# AI Hub Factory

**English** | [Русский](README.ru.md)

Self-hosted **AI Hub** for a small team (~5): one shared brain for chat, coding, ops, and documents — with hard cost control, privacy-first tooling, and a Cursor-like workflow across Web, Telegram, and VS Code.

## Goals

| Goal | What it means |
|------|----------------|
| **Cost-first** | Cheap models by default; strong models only when needed; daily/monthly budgets with hard stops |
| **Team continuum** | One conversation history across Web, Telegram, and VS Code — not five isolated Cursor seats |
| **Operator control** | Owner/admin SSH and infra tools on allowlisted (or owner-any) hosts; free-form shell off by default |
| **Privacy** | Local VS Code bridge for repo work; secrets stay in instance config, not in chat or git |
| **Honest product** | Capabilities and health endpoints say what actually works (tasks, MCP, indexer) — no fake “GA” |

Typical motivation: replace ~5× Cursor Pro with controlled pay-per-token usage and a hub you own.

## What you get

- **Dedicated / Shared** hubs from one codebase (`instances/<hub>/`)
- **Session modes:** Ask / Plan / Agent / Debug / Multitask
- **Niche agents** + skills catalog (prompt packs with routing)
- **Channels:** Web UI, Telegram bot, VS Code extension (PC bridge)
- **Tools:** web/http, docs/pptx, Hub files, local_* via VS Code, structured SSH, `telegram_send`
- **Operator Mode** for authorized infra ops
- **Usage** dashboard + CSV/JSON export
- **Docker Compose** production stack (API, bot, web, Postgres/pgvector, Redis)

## Stack

FastAPI · Next.js · aiogram · LiteLLM-compatible routing · PostgreSQL/pgvector · Redis/ARQ · Docker Compose · VS Code extension

## Repository layout

```
apps/          # api, web, worker, bot, vscode-extension, local-bridge
packages/      # core, llm, memory, agents, channels, mcp_manager, …
deploy/        # Dockerfiles, compose, install/update scripts, Ansible
instances/     # per-hub config (_template only in git)
docs/          # architecture, deploy, product, security, process, …
tests/
```

## Quick start (local)

```bash
# Prerequisites: Docker, Docker Compose, Git; for API-only: Python 3.12 + uv, Node 20+
cp -r instances/_template instances/dev
cp instances/dev/secrets.env.example instances/dev/secrets.env
# Edit instances/dev/hub.yaml and secrets.env (LLM keys, Telegram, seed users)

./deploy/scripts/install.sh --instance dev
curl http://localhost:8000/health
```

- API: `http://localhost:8000` (or mapped host port, e.g. `8100` in prod compose)
- Web: `http://localhost:3000` when the `web` compose profile is enabled

Dev without full Compose: see [docs/local-run.md](docs/local-run.md).

## How production deploy works

1. **One hub = one instance directory** under `instances/<id>/` (`hub.yaml` + `secrets.env`) plus one Compose project.
2. **Code delivery:** build context is the repo (or a deploy tarball). Images: `Dockerfile.api` / `.bot` / `.web` / `.worker`.
3. **Compose:** `deploy/docker/docker-compose.prod.yml` — Postgres, Redis, API, bot; **web** via profile `web`.
4. **Secrets:** never in git. Live only on the host under `instances/<id>/secrets.env` (and SSH keys / `known_hosts` as needed).
5. **Ops scripts:** `deploy/scripts/install.sh`, `update.sh`, `healthcheck.sh`; optional Ansible under `deploy/ansible/`.
6. **Health:** `GET /health` (DB/Redis + honesty flags for worker/MCP/indexer).

Details: [docs/deploy.md](docs/deploy.md), [docs/operations/PRODUCTION_RUNBOOK.md](docs/operations/PRODUCTION_RUNBOOK.md), [docs/how-to-use.ru.md](docs/how-to-use.ru.md).

### VS Code extension

```bash
cd apps/vscode-extension
npm install && npm run package
# Install the generated .vsix in VS Code, set aihub.apiUrl, then “AI Hub: Login”
```

## Documentation index

Every Markdown doc in this repository (excluding third-party / generated caches):

### Start here

| Doc | Description |
|-----|-------------|
| [docs/how-to-use.ru.md](docs/how-to-use.ru.md) | Connect Web / Telegram / VS Code (RU) |
| [docs/local-run.md](docs/local-run.md) | Local cookbook without full prod stack |
| [docs/deploy.md](docs/deploy.md) | Instance install, update, Ansible, restore |
| [docs/cost.md](docs/cost.md) | Budgets and cost model |
| [docs/privacy.md](docs/privacy.md) | Privacy / redaction model |
| [docs/agents.md](docs/agents.md) | Agent catalog overview |
| [docs/roadmap.md](docs/roadmap.md) | Product roadmap |
| [docs/phases.md](docs/phases.md) | Delivery phases |

### Architecture

| Doc | Description |
|-----|-------------|
| [docs/architecture.md](docs/architecture.md) | Modular monolith overview + diagrams |
| [docs/architecture/COMPONENTS.md](docs/architecture/COMPONENTS.md) | Component map |
| [docs/architecture/DATA_FLOW.md](docs/architecture/DATA_FLOW.md) | Data flows |
| [docs/architecture/target-architecture.md](docs/architecture/target-architecture.md) | Target architecture |
| [docs/assets/README.md](docs/assets/README.md) | Diagram assets |

### ADRs

| Doc | Description |
|-----|-------------|
| [docs/adr/001-modular-monolith.md](docs/adr/001-modular-monolith.md) | Modular monolith |
| [docs/adr/002-hub-scoped-tenancy.md](docs/adr/002-hub-scoped-tenancy.md) | Hub-scoped tenancy |
| [docs/adr/003-execution-model.md](docs/adr/003-execution-model.md) | Tool / worker execution |
| [docs/adr/004-model-gateway.md](docs/adr/004-model-gateway.md) | Model gateway |
| [docs/adr/005-delivery-process.md](docs/adr/005-delivery-process.md) | Delivery process |

### Product

| Doc | Description |
|-----|-------------|
| [docs/product/PRODUCT_STATE.md](docs/product/PRODUCT_STATE.md) | Current product state |
| [docs/product/FEATURE_MATRIX.md](docs/product/FEATURE_MATRIX.md) | Feature matrix / maturity |
| [docs/product/PRODUCT_ROADMAP.md](docs/product/PRODUCT_ROADMAP.md) | Product roadmap |
| [docs/product/USER_JOURNEYS.md](docs/product/USER_JOURNEYS.md) | User journeys |
| [docs/product/OPERATIONS_GUIDE.md](docs/product/OPERATIONS_GUIDE.md) | Operator guide |
| [docs/product/RELEASE_READINESS.md](docs/product/RELEASE_READINESS.md) | Release readiness |
| [docs/product/KNOWN_LIMITATIONS.md](docs/product/KNOWN_LIMITATIONS.md) | Known limitations |
| [docs/product/PROGRESS.md](docs/product/PROGRESS.md) | Progress notes |

### Security

| Doc | Description |
|-----|-------------|
| [docs/security/THREAT_MODEL.md](docs/security/THREAT_MODEL.md) | Threat model |
| [docs/security/SECURITY_CONTROLS.md](docs/security/SECURITY_CONTROLS.md) | Security controls |

### Operations & production

| Doc | Description |
|-----|-------------|
| [docs/operations/PRODUCTION_RUNBOOK.md](docs/operations/PRODUCTION_RUNBOOK.md) | Production runbook |
| [docs/operations/RELEASE_CHECKLIST.md](docs/operations/RELEASE_CHECKLIST.md) | Release checklist |
| [docs/operations/DISASTER_RECOVERY.md](docs/operations/DISASTER_RECOVERY.md) | Disaster recovery |
| [docs/production/PRODUCTION_READINESS_REPORT.md](docs/production/PRODUCTION_READINESS_REPORT.md) | Readiness report |
| [docs/production/SECURITY_AUDIT.md](docs/production/SECURITY_AUDIT.md) | Security audit notes |
| [docs/production/KNOWN_LIMITATIONS.md](docs/production/KNOWN_LIMITATIONS.md) | Prod limitations |
| [docs/production/RELEASE_CHECKLIST.md](docs/production/RELEASE_CHECKLIST.md) | Prod release checklist |
| [docs/production/DEPLOYMENT_VALIDATION.md](docs/production/DEPLOYMENT_VALIDATION.md) | Deploy validation |

### Quality & commercialization

| Doc | Description |
|-----|-------------|
| [docs/quality/TEST_STRATEGY.md](docs/quality/TEST_STRATEGY.md) | Test strategy |
| [docs/quality/AI_EVALUATION.md](docs/quality/AI_EVALUATION.md) | AI evaluation notes |
| [docs/commercialization/DECISIONS.md](docs/commercialization/DECISIONS.md) | Commercial decisions |
| [docs/commercialization/EXECUTION_PLAN.md](docs/commercialization/EXECUTION_PLAN.md) | Commercialization plan |
| [docs/commercialization/BLOCKERS.md](docs/commercialization/BLOCKERS.md) | Blockers |
| [docs/commercialization/KNOWN_LIMITATIONS.md](docs/commercialization/KNOWN_LIMITATIONS.md) | Limitations |
| [docs/commercialization/PROGRESS.md](docs/commercialization/PROGRESS.md) | Progress |
| [docs/commercialization/DEPLOYMENT_REPORT.md](docs/commercialization/DEPLOYMENT_REPORT.md) | Deployment report |
| [docs/commercialization/AUDIT_RECONCILIATION.md](docs/commercialization/AUDIT_RECONCILIATION.md) | Audit reconciliation |
| [docs/commercialization/FINAL_SECURITY_AUDIT.md](docs/commercialization/FINAL_SECURITY_AUDIT.md) | Final security audit |
| [docs/commercialization/FINAL_TEST_REPORT.md](docs/commercialization/FINAL_TEST_REPORT.md) | Final test report |
| [docs/commercialization/FINAL_PRODUCTION_READINESS.md](docs/commercialization/FINAL_PRODUCTION_READINESS.md) | Final readiness |

### Audit, process, execution

| Doc | Description |
|-----|-------------|
| [docs/audit/architecture-review.md](docs/audit/architecture-review.md) | Architecture review |
| [docs/audit/security-review.md](docs/audit/security-review.md) | Security review |
| [docs/audit/code-quality.md](docs/audit/code-quality.md) | Code quality |
| [docs/audit/feature-completeness.md](docs/audit/feature-completeness.md) | Feature completeness |
| [docs/audit/technical-debt.md](docs/audit/technical-debt.md) | Technical debt |
| [docs/audit/performance-review.md](docs/audit/performance-review.md) | Performance |
| [docs/audit/production-readiness.md](docs/audit/production-readiness.md) | Production readiness notes |
| [docs/audit/problem-registry.md](docs/audit/problem-registry.md) | Problem registry |
| [docs/audit/open-threads.md](docs/audit/open-threads.md) | Open threads |
| [docs/process/README.md](docs/process/README.md) | Delivery process |
| [docs/process/CHARTER.md](docs/process/CHARTER.md) | Process charter |
| [docs/process/templates/](docs/process/templates/) | Task / thread / requirement / decision templates |
| [docs/process/cycles/C001-phase0-audit.md](docs/process/cycles/C001-phase0-audit.md) | Cycle C001 |
| [docs/process/cycles/C002-core-stability.md](docs/process/cycles/C002-core-stability.md) | Cycle C002 |
| [docs/process/cycles/C003-honesty-ci.md](docs/process/cycles/C003-honesty-ci.md) | Cycle C003 |
| [docs/execution/PROGRESS.md](docs/execution/PROGRESS.md) | Execution progress |

### Project meta

| Doc | Description |
|-----|-------------|
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contributing (EN) |
| [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md) | Участие (RU) |
| [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) | Code of conduct |
| [LICENSE](LICENSE) | MIT |

Skill playbooks (runtime catalog, not product docs): `packages/skills/skills_catalog/*.md`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Discussions and PRs welcome; do not commit secrets, real instance data, or AI agent plan/prompt scratch files.

## License

[MIT](LICENSE)
