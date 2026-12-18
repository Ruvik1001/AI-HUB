# ADR-004 (Local AI): Models never in Extension Host

- **Status:** Accepted (design)
- **Context:** VS Code Extension Host is a crash/OOM domain; Prompt requires Local AI Manager independent of Extension Host for **inference**.
- **Decision:** Local AI Manager **UI** may live in the extension (webview). All model load/infer runs in Local Inference Runtime. Extension talks loopback. Runtime supervised as OS service/sidecar (future installer).
- **Rejected:** llama.cpp node addon inside extension; embedding Runtime inside Electron renderer.
- **Consequences:** Need Runtime lifecycle UX (install/start/detect); dual-process debugging.

Russian: [ADR-004-ui-outside-extension-host-models.ru.md](ADR-004-ui-outside-extension-host-models.ru.md).
