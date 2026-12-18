# Local Inference Runtime (Этап 3)

Отдельный OS-процесс: `apps/local-runtime`, CLI `aihub-local-runtime`.

Не в Hub API и не в Extension Host. Singleton-lock, loopback-only, падение движка/модели не роняет Runtime/IDE.

Адаптеры: **fixture** (официальный subprocess для тестов), **ollama**, **llamacpp** (`llama-server`) — с честными capability flags и allowlist Process Manager.

Канон: [RUNTIME.md](RUNTIME.md).
