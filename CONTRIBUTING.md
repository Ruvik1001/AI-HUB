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

## Workflow

- Create a branch from `main`
- Keep changes focused; prefer small PRs
- Add/adjust tests for the slice you touch
- Run `ruff check` and `pytest` before opening a PR
- Do **not** commit secrets, real `instances/*` data, or host inventories with IPs

## Commit style

Short, imperative messages focused on *why*. Example: `feat(api): hard-stop chat when daily budget exceeded`.

Optional co-author trailer (when pairing):

```
Co-authored-by: GerardDugal <gerarddugal@users.noreply.github.com>
```

## Docs

User-facing docs live in `docs/` (EN). Russian mirrors where noted (`README.ru.md`, `CONTRIBUTING.ru.md`). Keep Mermaid diagrams in Markdown; regenerate assets under `docs/assets/` when diagrams change.

## Code of conduct

Be respectful. No harassment. Security reports: open a private security advisory or email the maintainers — do not file public issues with exploit details.
