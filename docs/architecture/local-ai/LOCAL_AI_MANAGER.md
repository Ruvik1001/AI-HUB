# Local AI Manager (Stage 9 — IDE)

UI lives in **AI-HUB IDE** extension: `AI-HUB-IDE/extensions/ai-hub`.

## Boundary

- Extension Host talks to Local Inference Runtime over **loopback HTTP** (`LocalRuntimeClient`).
- **No model weights / inference in Extension Host.**
- Runtime crash → Manager shows disconnected; Chat/Hub features keep working.

## Surfaces

- Command: **AI Hub: Local AI Manager**
- Dashboard: health, RAM/VRAM/disk (factual only — `—` when unknown), loaded models, policy, fallback flag
- Recommendations: recomputed from each hardware snapshot (28 GiB → 21 GiB Docker scenario)
- Modes: Auto / Performance / Economy / Privacy First / Manual / Cloud Only
- Install / import GGUF / delete / clear cache — explicit confirm for downloads
- Notifications: throttled (runtime down, pressure, RAM drop, model switch, fallback blocked)

## Config

- `aihub.localRuntimeUrl` (default `http://127.0.0.1:8741`, loopback only)

Russian: [LOCAL_AI_MANAGER.ru.md](LOCAL_AI_MANAGER.ru.md).
