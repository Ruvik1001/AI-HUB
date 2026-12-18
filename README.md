# AI Hub Factory

**English** | [Русский](README.ru.md)

Self-hosted **AI Hub** for a small team (~5): one shared brain for chat, coding, ops, and documents — with hard cost control, privacy-first tooling, and a Cursor-like workflow across Web, Telegram, and VS Code.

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

More: [docs/local-run.md](docs/local-run.md), [docs/deploy.md](docs/deploy.md), [docs/features.md](docs/features.md).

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
| Vulnerability reporting | [SECURITY.md](SECURITY.md) | — |
| Operations | [docs/operations.md](docs/operations.md) | [docs/operations.ru.md](docs/operations.ru.md) |
| Engineering audit | [docs/engineering/CURRENT_STATE.md](docs/engineering/CURRENT_STATE.md) | — |
| Release candidate (Prompt 15) | [docs/releases/RELEASE_CANDIDATE_REPORT.md](docs/releases/RELEASE_CANDIDATE_REPORT.md) | [docs/releases/RELEASE_CANDIDATE_REPORT.ru.md](docs/releases/RELEASE_CANDIDATE_REPORT.ru.md) |
| Final acceptance (E2E scorecard) | [docs/engineering/FINAL_ACCEPTANCE.md](docs/engineering/FINAL_ACCEPTANCE.md) | — |
| Release / maintainers | [docs/engineering/RELEASE.md](docs/engineering/RELEASE.md) | — |
| Changelog | [CHANGELOG.md](CHANGELOG.md) | — |
| Launch drafts (Habr/Dev.to/Reddit) | [docs/launch/](docs/launch/) | — |
| Contributing | [CONTRIBUTING.md](CONTRIBUTING.md) | [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md) |
| Code of conduct | [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) | — |
| License | [LICENSE](LICENSE) | — |

Diagram assets: [docs/assets/](docs/assets/).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
