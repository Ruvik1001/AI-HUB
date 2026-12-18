# Getting Started — Local AI Platform

Local inference runs in a **separate OS process** (Local Inference Runtime), not inside the IDE Extension Host or Hub API.

## Quick path

1. Install Platform deps / Runtime: `uv sync --all-packages` (see [INSTALLATION.md](INSTALLATION.md)).
2. Start Runtime: `aihub-local-runtime serve --adapter fixture` (or `ollama` / `llamacpp` when engines are installed).
3. Open AI-HUB IDE → command **AI Hub: Local AI Manager**.
4. Review hardware profile → pick a catalog model → confirm license → install → run a local chat.

Cloud Hub chat continues to work **without** Runtime or any local model.

## Mental model

```
IDE ──loopback──▶ Local Runtime ──child──▶ Engine (Ollama / llama.cpp / fixture)
Hub ──outbound──▶ Device Gateway (opt-in) ──▶ same Runtime
```

## Next

- [HARDWARE_REQUIREMENTS.md](HARDWARE_REQUIREMENTS.md)
- [MODEL_MANAGEMENT.md](MODEL_MANAGEMENT.md)
- [PRIVACY.md](PRIVACY.md)
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md)
