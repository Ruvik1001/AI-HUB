# AI Hub Factory

**English** | [Русский](README.ru.md)

Self-hosted **AI Hub**: one shared brain for chat, coding, ops, and documents — with hard cost control, privacy-first tooling, and a Cursor-like workflow across Web, Telegram, and VS Code.

**Starter scenario:** a small team (on the order of ~5 active operators) on a single-node Compose deploy. That is a **recommended starting point**, not a hard technical user census limit. Scale knobs and capacity model: [docs/engineering/CAPACITY_AND_SCALING.md](docs/engineering/CAPACITY_AND_SCALING.md). Do **not** claim “1000 users proven” without load evidence.

## Who it is for

- Self-hosted teams from a small starter Hub to larger single-org deployments (architecture targets 1000+ *accounts*; concurrent AI load is a separate metric)  
- Operators who accept **pilot** honesty: beta surfaces, no invented SLAs/certifications  
- Contributors comfortable with Docker, Python, and optional Node  

**Not** a Microsoft product, Marketplace extension host, or managed SaaS with commercial support (see [docs/community/SUPPORT.md](docs/community/SUPPORT.md)).

## Goals

| Goal | What it means |
|------|----------------|
| **Cost-first** | Cheap models by default; strong models only when needed; hard budgets |
| **Team continuum** | One conversation history across Web, Telegram, and VS Code |
| **Operator control** | SSH/infra for authorized roles; free-form shell off by default |
| **Privacy** | Local VS Code bridge; secrets only in instance config |
| **Honest product** | Health/capabilities reflect what actually works |

## What you get

- Dedicated / Shared hubs from one codebase (`instances/<hub>/`)
- Modes: Ask / Plan / Agent / Debug / Multitask
- Niche agents + skills; Web + Telegram + VS Code
- Tools: web/docs, local_* via VS Code, structured SSH, `telegram_send`
- Operator Mode, usage dashboards, Docker Compose prod stack

## Stack

FastAPI · Next.js · aiogram · OpenAI-compatible ModelRouter (optional LiteLLM gateway) · PostgreSQL · Redis/ARQ · Docker Compose · VS Code extension

**Honesty:** see [docs/features.md](docs/features.md) — MCP/artifacts/ops are **beta**; no pgvector in current migrations; no compliance certifications claimed.

## Architecture (diagram)

![High-level architecture](docs/assets/architecture.png)

More: [docs/architecture.md](docs/architecture.md). **UI screenshots from a live current build:** not bundled in this pass (diagrams only — see [docs/assets/README.md](docs/assets/README.md)).

## Repository layout

```
apps/          # api, web, worker, bot, vscode-extension, local-bridge
packages/      # core, llm, memory, agents, channels, …
deploy/        # Docker, install/update, Ansible
instances/     # per-hub config (_template only in git)
docs/          # bilingual product docs (EN .md / RU .ru.md)
tests/
```

## Quick start

Prereqs: Docker Compose, Python 3.12+, [uv](https://github.com/astral-sh/uv), Node 20+ (web/extension).  
Secrets: copy **only** from `instances/_template/secrets.env.example` — never ask maintainers for private keys.

**Contributor one-command check** (after `uv sync`):

```bash
./scripts/dev_check.sh          # Linux/macOS
# or
./scripts/dev_check.ps1         # Windows
```

Dev Container: open the repo in VS Code / compatible host → [`.devcontainer/`](.devcontainer/).

```bash
cp -r instances/_template instances/dev
cp instances/dev/secrets.env.example instances/dev/secrets.env
# Edit hub.yaml + secrets.env (LLM provider keys; change JWT/seed defaults)

./deploy/scripts/install.sh --instance dev
curl -s http://localhost:8000/livez
curl -s http://localhost:8000/readyz
curl -s http://localhost:8000/health
```

- API: `http://localhost:8000` (prod compose often maps `8100`)
- Web: enable Compose profile `web` → port `3000` / `3100`
- Reproducible demos: [docs/demo/README.md](docs/demo/README.md) → `uv run python scripts/demo_scenarios.py --all`

More: [docs/local-run.md](docs/local-run.md), [docs/deploy.md](docs/deploy.md), [docs/features.md](docs/features.md), [docs/ux/OPERATOR_FIRST_RUN.md](docs/ux/OPERATOR_FIRST_RUN.md).

## Production deploy (short)

1. One hub = `instances/<id>/` + one Compose project  
2. Build from repo / tarball (`Dockerfile.api|.bot|.web`)  
3. Secrets only on the host (`secrets.env`)  
4. `GET /health` must be green  

Details: [docs/deploy.md](docs/deploy.md), [docs/operations.md](docs/operations.md).

## Documentation

| Topic | English | Русский |
|-------|---------|---------|
| Feature matrix (honest) | [docs/features.md](docs/features.md) | [docs/features.ru.md](docs/features.ru.md) |
| API | [docs/api.md](docs/api.md) | [docs/api.ru.md](docs/api.ru.md) |
| Demo scenarios | [docs/demo/README.md](docs/demo/README.md) | — |
| Architecture | [docs/architecture.md](docs/architecture.md) | [docs/architecture.ru.md](docs/architecture.ru.md) |
| Deploy | [docs/deploy.md](docs/deploy.md) | [docs/deploy.ru.md](docs/deploy.ru.md) |
| Local run | [docs/local-run.md](docs/local-run.md) | [docs/local-run.ru.md](docs/local-run.ru.md) |
| How to use | [docs/how-to-use.md](docs/how-to-use.md) | [docs/how-to-use.ru.md](docs/how-to-use.ru.md) |
| Cost | [docs/cost.md](docs/cost.md) | [docs/cost.ru.md](docs/cost.ru.md) |
| Privacy | [docs/privacy.md](docs/privacy.md) | [docs/privacy.ru.md](docs/privacy.ru.md) |
| Agents & skills | [docs/agents.md](docs/agents.md) | [docs/agents.ru.md](docs/agents.ru.md) |
| Artifact Factory (DOCX/PPTX QA) | [docs/artifacts.md](docs/artifacts.md) | [docs/artifacts.ru.md](docs/artifacts.ru.md) |
| Integrations | [docs/integrations.md](docs/integrations.md) | [docs/integrations.ru.md](docs/integrations.ru.md) |
| Ops / Incidents | [docs/ops.md](docs/ops.md) | [docs/ops.ru.md](docs/ops.ru.md) |
| VS Code extension | [docs/vscode-extension.md](docs/vscode-extension.md) | [docs/vscode-extension.ru.md](docs/vscode-extension.ru.md) |
| Request flow | [docs/request-flow.md](docs/request-flow.md) | [docs/request-flow.ru.md](docs/request-flow.ru.md) |
| Roadmap | [docs/roadmap.md](docs/roadmap.md) | [docs/roadmap.ru.md](docs/roadmap.ru.md) |
| Security | [docs/security.md](docs/security.md) | [docs/security.ru.md](docs/security.ru.md) |
| Vulnerability reporting | [SECURITY.md](SECURITY.md) | [SECURITY.ru.md](SECURITY.ru.md) |
| Operations | [docs/operations.md](docs/operations.md) | [docs/operations.ru.md](docs/operations.ru.md) |
| Backup / restore | [docs/operations/BACKUP_RESTORE.md](docs/operations/BACKUP_RESTORE.md) | [docs/operations/BACKUP_RESTORE.ru.md](docs/operations/BACKUP_RESTORE.ru.md) |
| Upgrade / rollback | [docs/operations/UPGRADE_AND_ROLLBACK.md](docs/operations/UPGRADE_AND_ROLLBACK.md) | [docs/operations/UPGRADE_AND_ROLLBACK.ru.md](docs/operations/UPGRADE_AND_ROLLBACK.ru.md) |
| Model providers | [docs/llm/PROVIDERS_AND_ROUTING.md](docs/llm/PROVIDERS_AND_ROUTING.md) | [docs/llm/PROVIDERS_AND_ROUTING.ru.md](docs/llm/PROVIDERS_AND_ROUTING.ru.md) |
| Engineering audit | [docs/engineering/CURRENT_STATE.md](docs/engineering/CURRENT_STATE.md) | [docs/engineering/CURRENT_STATE.ru.md](docs/engineering/CURRENT_STATE.ru.md) |
| ADRs | [docs/engineering/ADR/](docs/engineering/ADR/) | — |
| Service architecture (Prompt 24) | [docs/engineering/SERVICE_ARCHITECTURE.md](docs/engineering/SERVICE_ARCHITECTURE.md) | [docs/engineering/SERVICE_ARCHITECTURE.ru.md](docs/engineering/SERVICE_ARCHITECTURE.ru.md) |
| Capacity / scaling | [docs/engineering/CAPACITY_AND_SCALING.md](docs/engineering/CAPACITY_AND_SCALING.md) | [docs/engineering/CAPACITY_AND_SCALING.ru.md](docs/engineering/CAPACITY_AND_SCALING.ru.md) |
| Community (support, triage, cadence) | [docs/community/](docs/community/) | — |
| OSS readiness | [docs/community/OSS_READINESS.md](docs/community/OSS_READINESS.md) | [docs/community/OSS_READINESS.ru.md](docs/community/OSS_READINESS.ru.md) |
| Supply chain / SBOM | [docs/releases/SUPPLY_CHAIN.md](docs/releases/SUPPLY_CHAIN.md) | [docs/releases/SUPPLY_CHAIN.ru.md](docs/releases/SUPPLY_CHAIN.ru.md) |
| Release / maintainers SOP | [docs/engineering/RELEASE.md](docs/engineering/RELEASE.md) | — |
| Maintainers map | [MAINTAINERS.md](MAINTAINERS.md) | [MAINTAINERS.ru.md](MAINTAINERS.ru.md) |
| Changelog | [CHANGELOG.md](CHANGELOG.md) | — |
| Third-party notices | [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) | — |
| Contributing | [CONTRIBUTING.md](CONTRIBUTING.md) | [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md) |
| Code of conduct | [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) | [CODE_OF_CONDUCT.ru.md](CODE_OF_CONDUCT.ru.md) |
| License | [LICENSE](LICENSE) | — |

Diagram assets: [docs/assets/](docs/assets/). Companion IDE: [AI-HUB-IDE](https://github.com/Ruvik1001/AI-HUB-IDE).

## Limitations (read before promoting)

- Pilot channel (`0.2.0-pilot`) — **NO-GO for GA** until [FINAL_ACCEPTANCE](docs/engineering/FINAL_ACCEPTANCE.md) says otherwise  
- No commercial support/SLA; Cosign signing **UNVERIFIED** until OIDC publish evidence  
- Multi-tenant shared DB unsupported; MCP/artifacts/integrations **beta**  
- Do not invent performance %, uptime, or customer logos  

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Prefer small PRs; `good first issue` only when a maintainer verified the task ([docs/community/TRIAGE.md](docs/community/TRIAGE.md)).

## License

[MIT](LICENSE). Preserve third-party notices in distributions ([THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
