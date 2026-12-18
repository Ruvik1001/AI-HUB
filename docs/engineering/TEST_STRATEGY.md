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

# Load / chaos — see scripts; do not claim PASS if NOT RUN
```

## Rules

- Skip ≠ Pass  
- Do not delete failing tests to green CI  
- Mocks OK for paid LLM; infra guarantees need real PG/Redis when marked  

Russian: [TEST_STRATEGY.ru.md](TEST_STRATEGY.ru.md).
