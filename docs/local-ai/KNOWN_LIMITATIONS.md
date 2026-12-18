# Known Limitations — Local AI

1. **macOS / ARM64 packaging** — build recipes exist; runners **NOT VERIFIED** in CI yet.
2. **Live Ollama / llama.cpp** — opt-in markers; not required for default CI green.
3. **Device Gateway durability** — in-process registry suitable for single-node beta; durable multi-node DB is future work.
4. **Performance numbers** — only fixture-engine measurements are published from automated harness; do not treat them as GGUF throughput.
5. **VRAM sampling** — best-effort; sim profiles cover scheduler gates without physical GPUs.
6. **IDE E2E UI automation** — Manager flow covered via Runtime API + pure TS unit tests; full GUI click-through is limited.
7. **Hub↔device inference lease** — functional in tests; production HA of gateway store not claimed.
