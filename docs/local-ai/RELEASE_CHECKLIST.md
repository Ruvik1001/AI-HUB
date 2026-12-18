# Release Checklist — Local AI

- [ ] `uv sync --all-packages`
- [ ] `ruff check` / architecture / docs_ru gates
- [ ] `pytest -m "local_runtime or regression"` (incl. hardware profiles, hardening, e2e)
- [ ] `pytest tests/test_local_ai_performance.py` — attach measured JSON (no invented numbers)
- [ ] IDE extension `npm test` (when AI-HUB-IDE present)
- [ ] `python scripts/packaging/build_local_runtime.py` — confirm **no** weights in wheel
- [ ] Platforms: only mark verified runners in acceptance report
- [ ] Security: tools forbidden; loopback bind; diagnose redaction
- [ ] Docs under `docs/local-ai/` match behaviour
- [ ] Fill `docs/releases/LOCAL_AI_RELEASE_ACCEPTANCE_REPORT.md` with honest status
- [ ] No production publish without explicit approval
