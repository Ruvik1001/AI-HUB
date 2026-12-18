# Developer Guide — Local AI

## Packages

| Area | Location |
|------|----------|
| Runtime | `apps/local-runtime` → `ai_hub_local_runtime` |
| Contracts / router / privacy / cost | `packages/llm` |
| Device Gateway | `packages/agents/.../device_gateway` |
| IDE Manager | `AI-HUB-IDE/extensions/ai-hub` |

## Do not

- Run models in API or Extension Host
- Fork a second ModelRouter
- Ship GGUF in IDE/Runtime wheels
- Execute tools from Runtime chat

## Tests

```bash
pytest -q -m local_runtime
pytest -q tests/test_local_ai_hardware_profiles.py tests/test_local_ai_e2e.py
pytest -q tests/test_local_ai_regression.py
pytest -q -m load tests/test_local_ai_performance.py   # measured fixture timings
```

Markers: `local_runtime`, `e2e`, `load`, `live_ollama`, `live_llamacpp` (opt-in).

## Packaging

`python scripts/packaging/build_local_runtime.py`
