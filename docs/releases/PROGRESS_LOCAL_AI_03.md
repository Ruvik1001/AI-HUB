# PROGRESS — Local AI Platform Stage 3 (Local Inference Runtime)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-19 |
| Status | **DONE** (Runtime process + adapters + loopback API + tests) |
| Hub Device Gateway / IDE UI | **Not this stage** |
| Package | `apps/local-runtime` → `ai-hub-local-runtime` |

## Delivered

- Isolated Runtime process: lifecycle lock, logging, health/ready, graceful shutdown, version endpoint
- ProcessManager: allowlisted executables/args, no shell from metadata, start timeout, cleanup
- Adapters: **fixture** (real HTTP subprocess), **ollama** (official `/api` + probe), **llamacpp** (`llama-server`)
- Residency: load/unload + faulty model isolation (engine/model fail ≠ Runtime/IDE fail)
- Loopback API: auth tokens, Origin/CSRF-style headers, rate limit, body size, streaming SSE, negotiate
- Resource checks (disk) + basic hardware profile
- Tests: unit + ASGI integration + **process-level** serve; live Ollama opt-in (`live_ollama`)

## Evidence

```text
.venv\Scripts\python.exe -m pytest tests/test_local_runtime_unit.py tests/test_local_runtime_integration.py tests/test_inference_contracts.py -q
→ 35 passed, 1 skipped (2026-12-19)
```

Live Ollama/llama.cpp: not claimed PASS without binaries/models on the machine (`pytest -m live_ollama`).

## Docs

- `docs/architecture/local-ai/RUNTIME.md` (+ `.ru.md`)
