# Local Inference Runtime (Stage 3)

Separate OS process: `apps/local-runtime` → package `ai-hub-local-runtime`, CLI `aihub-local-runtime`.

## Isolation

- Not inside Hub API or VS Code Extension Host
- Singleton lock under `~/.aihub/local-runtime/locks/`
- Child engine crash / model fault → residency marks faulty; Runtime stays up; IDE unaffected
- Default bind: `127.0.0.1` only (refuses `0.0.0.0`)

## Adapters (justified)

| Adapter | Why | Caps honesty |
|---------|-----|----------------|
| **fixture** | Official subprocess OpenAI-compat engine for CI/process tests | streaming only |
| **ollama** | Mature local server; native `/api/chat` + OpenAI `/v1` | probe `/api/tags` + `/api/show`; tools/vision only after show |
| **llamacpp** | Official `llama-server` OpenAI-compat | streaming; tools/structured off until jinja/schema path enabled |

No engines added “for count”. ProcessManager allowlists binaries/args; never exec shell from model metadata.

## Loopback API

| Route | Auth |
|-------|------|
| `GET /health`, `/ready`, `/v1/version` | public |
| `POST /v1/auth/token` | `X-AIHub-Bootstrap: <secret>` |
| `POST /v1/chat/completions`, models, caps, diagnostics | Bearer short-lived token + Origin / `X-AIHub-Client` |

Also: rate limit, max body size, capability negotiate (`LOCAL_AI_API_VERSION`).

## Run

```text
aihub-local-runtime serve --adapter fixture
# or AIHUB_LR_ADAPTER=ollama|llamacpp
```

Russian: [RUNTIME.ru.md](RUNTIME.ru.md).
