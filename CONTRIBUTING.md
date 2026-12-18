# Contributing

Thanks for helping improve AI Hub Factory.

## Development setup

1. Python 3.12+ with [uv](https://github.com/astral-sh/uv)
2. Node.js 20+
3. Docker Compose

```bash
uv sync
uv run pytest
cd apps/web && npm install && npm run lint
```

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
- Use **Issues** for concrete bugs and accepted work items (or registry entries under `docs/audit/`)
- Security vulnerabilities: private advisory / maintainer contact — never public exploit detail

## Commit style

Short, imperative messages focused on *why*. Example: `feat(api): hard-stop chat when daily budget exceeded`.

## Docs

User-facing and engineering docs live in `docs/`. Russian mirrors: `README.ru.md`, `CONTRIBUTING.ru.md`. Keep Mermaid in Markdown; regenerate assets under `docs/assets/` when diagrams change. The full doc index is in [README.md](README.md#documentation-index).

## Code of conduct

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Be respectful. No harassment.
