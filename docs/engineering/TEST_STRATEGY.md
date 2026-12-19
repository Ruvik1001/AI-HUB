# Test strategy (Prompt 24)

## Pyramid

| Layer | Marker / path | PR CI |
|-------|---------------|-------|
| Unit | `@pytest.mark.unit` + unmarked fast | yes |
| Integration | `@pytest.mark.integration` / `postgres` | optional job |
| Contract | `@pytest.mark.contract` + architecture/hub-ide | yes where fast |
| Regression | `@pytest.mark.regression` | yes |
| E2E | `@pytest.mark.e2e` / Playwright | release / nightly |
| Load | `@pytest.mark.load` / `scripts/load/*` | release |
| Chaos | `@pytest.mark.chaos` / `scripts/chaos/*` | staging |

## Commands

```bash
# Fast PR default
uv run pytest -q -m "not postgres and not libreoffice and not live_llm and not load and not chaos and not e2e"

# Role isolation + resilience
uv run pytest -q tests/test_worker_role_isolation.py tests/test_resilience.py tests/test_mcp_degradation.py

# Postgres (needs DATABASE_URL + migrated aihub_app)
uv run pytest -q -m postgres

# Live ARQ enqueue (CI Prompt 03c) — AIHUB_SKIP_ARQ must be 0; skip-all fails the job
AIHUB_SKIP_ARQ=0 REDIS_URL=redis://localhost:6379/0 \
  uv run pytest -q tests/test_arq_enqueue_live.py -rs

# Load / chaos — see scripts; do not claim PASS if NOT RUN
```

## Rules

- Skip ≠ Pass  
- Do not delete failing tests to green CI  
- Mocks OK for paid LLM; infra guarantees need real PG/Redis when marked  
- Default unit CI still sets `AIHUB_SKIP_ARQ=1`; a **separate** CI step proves enqueue without that flag  

Russian: [TEST_STRATEGY.ru.md](TEST_STRATEGY.ru.md).
