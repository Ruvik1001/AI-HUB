# Contributing

Thanks for helping improve AI Hub Factory.

## Development setup

1. Python 3.12+ with [uv](https://github.com/astral-sh/uv)
2. Node.js 20+
3. Docker Compose  
   Optional: [Dev Container](.devcontainer/)

```bash
uv sync
./scripts/dev_check.sh    # or scripts/dev_check.ps1 on Windows
# Equivalent pieces:
uv run pytest -q -m "not postgres and not libreoffice"
cd apps/web && npm install && npm run lint
```

Ownership map: [MAINTAINERS.md](MAINTAINERS.md). Community policies: [docs/community/](docs/community/).

## Branches

- Default branch: **`main`** (stable / releasable)
- Work in a topic branch: `feat/…`, `fix/…`, `docs/…`, `chore/…`
- Keep branches short-lived; rebase or merge from `main` before opening a PR
- Do not push experimental AI plan dumps, personal prompts, or secrets onto `main`

## Pull requests

- One focused change set per PR (prefer small PRs)
- Describe **why** and how to test
- Add/adjust tests for the slice you touch
- Before opening: `ruff check` and `uv run pytest` (plus web lint if you touched `apps/web`)
- Do **not** commit:
  - secrets, real `instances/*` data, host inventories with IPs
  - AI agent scratch (`.cursor/` plans, `*.plan.md`, personal prompt dumps)
- Link related Issues / Discussions when relevant
- Maintainers may squash-merge; keep the title useful in history

## Discussions

- Use **GitHub Discussions** for design questions, RFCs, and “should we…?” threads
- Use **Issues** (templates under `.github/ISSUE_TEMPLATE/`) for concrete bugs and accepted work items
- Security vulnerabilities: [SECURITY.md](SECURITY.md) — never public exploit detail
- Release / maintainer SOP: [docs/engineering/RELEASE.md](docs/engineering/RELEASE.md)
- Before claiming a feature is “ready”, check [docs/features.md](docs/features.md)

## Commit style

Short, imperative messages focused on *why*. Example: `feat(api): hard-stop chat when daily budget exceeded`.

## Docs

Product docs live in `docs/` as bilingual pairs: English `*.md`, Russian `*.ru.md`. Root mirrors: `README.ru.md`, `CONTRIBUTING.ru.md`. Keep Mermaid in Markdown; assets under `docs/assets/`. Index: [README.md](README.md#documentation).

## Code of conduct

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Be respectful. No harassment.
