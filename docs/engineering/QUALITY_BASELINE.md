# Quality baseline

**Captured:** 2026-12-18 on Windows host (PowerShell), repo `d:\Project\AI-HUB`.

## Commands run (this audit)

| Check | Command | Result |
|-------|---------|--------|
| Ruff | `uv run ruff check .` | **PASS** (exit 0) — “All checks passed!” |
| Pytest (SQLite unit, LLM_MOCK) | `uv run pytest -q` | **PASS** — **84 passed** in ~38s |
| Compose (dev) | `docker compose -f deploy/docker/docker-compose.yml config --quiet` | **PASS** (exit 0) |
| Web lint | `cd apps/web && npm run lint` | **PASS** with warnings (hooks deps on chat/tasks; font in layout) |
| Web build | `cd apps/web && npm run build` | **PASS** (exit 0) |
| VS Code typecheck | `cd apps/vscode-extension && npx tsc -p . --noEmit` | **PASS** (exit 0; after npm ci if needed) |
| Migrate import | `uv run python -c "... upgrade_head ..."` | Function importable; revisions `0001`, `0002` listed |
| Local Alembic → Postgres `localhost:5432` | same as CI `upgrade_head(postgresql+asyncpg://aihub:aihub@localhost:5432/aihub)` | **FAIL / not available** — `ConnectionResetError` (no usable local Postgres in this session) |
| pip-audit | attempted; bad reqs path in this session | **NOT RUN successfully** |
| gitleaks | not run locally | **NOT RUN** (CI job exists) |
| CI Postgres+Redis integration subset | not re-run locally | **NOT RUN here** (defined in `.github/workflows/ci.yml`) |
| `docker-compose.prod.yml` config | not run | **NOT RUN** |
| Bot tests / chat E2E | n/a | **NO SUITE** |
| Artifact factory / golden OOXML | structural | `tests/test_artifact_factory.py` (LO optional) |
| Official `mcp` / `litellm` import | `importlib.util.find_spec` | Both **False** |

## CI reference (expected on GitHub)

From `.github/workflows/ci.yml`:

- python: uv sync, ruff, pytest (sqlite), alembic upgrade on service Postgres, integration subset on Postgres+Redis, gitleaks CLI, pip-audit  
- compose: dev compose config only  
- web: npm ci, lint, build  

**Launch CI expansion (2026-12-18):** vscode-extension typecheck+test, prod compose config, wider Postgres integration subset (MCP/product/integrations/ops/artifacts/tenancy), migration smoke, SBOM/Trivy/npm-audit as **report-only** (`continue-on-error`). Still absent: bot E2E, full RLS behavioral suite, signed releases, published performance numbers.

## Security / UX / artifact quality (baseline judgment)

| Dimension | Baseline | Evidence |
|-----------|----------|----------|
| Auth | JWT + bcrypt present | tests_health_and_auth |
| Tool policy | default-deny allowlist | test_policy_engine, test_ssh_security |
| MCP | experimental; deny without grant; no fake runtime success | test_mcp_and_memory |
| Product honesty API | capabilities statuses | test_product_surface |
| Artifact QA | structural OOXML + typed models; LO PDF optional | `artifact_factory`; call-count gates interim |
| VS Code UX | plain text bubbles | chatPanel.ts textContent |
| Tenancy tests | SQLite hub filters | test_tenancy_leak; **not** RLS |

Subjective scores avoided; use pass/fail + “absent” above.

## How to refresh this baseline

Re-run the PASS rows after each P0/P1 milestone; append date and commit SHA. Never claim a check passed without a command result.
