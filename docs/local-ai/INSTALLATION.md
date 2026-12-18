# Installation — Local AI Platform

## Prerequisites

- Python 3.11+ (3.12 recommended)
- AI-HUB workspace with `uv`
- Optional engines: Ollama and/or `llama-server` on PATH
- AI-HUB IDE / Code-OSS host with `extensions/ai-hub`

## Install Runtime

See also [packaging/local-runtime/INSTALL.md](../../packaging/local-runtime/INSTALL.md).

```bash
cd AI-HUB
uv sync --all-packages
aihub-local-runtime version
aihub-local-runtime serve --adapter fixture
```

Environment (selected):

| Variable | Default | Meaning |
|----------|---------|---------|
| `AIHUB_LR_HOST` | `127.0.0.1` | Loopback only |
| `AIHUB_LR_PORT` | `8741` | Loopback port |
| `AIHUB_LR_ADAPTER` | `fixture` | `fixture` \| `ollama` \| `llamacpp` |
| `AIHUB_LR_DATA_DIR` | `~/.aihub/local-runtime` | Models, secret, logs |

## IDE

Install/enable the `ai-hub` extension. No model weights ship with the extension. Local AI Manager is optional.

## Uninstall / recovery

Documented in packaging INSTALL. Delete `~/.aihub/local-runtime` only if you intend to wipe local models and the bootstrap secret.
