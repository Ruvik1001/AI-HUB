# Local AI — component catalog

Each row is a **logical** component. Unless noted, it lives **inside** the Local Inference Runtime process.

| # | Component | Responsibility | Public interfaces | I/O | Depends on | Failure mode | Resources | Security boundary | Testability | Scale |
|---|-----------|----------------|-------------------|-----|------------|--------------|-----------|-------------------|-------------|-------|
| 1 | **Local Inference Runtime** | Own process: load models, run completions/embeddings, expose loopback API + Hub agent | Loopback HTTP (`127.0.0.1` only); outbound Hub agent | Req/prompt → tokens; health | OS, adapters | Crash ≠ IDE/API; Hub marks device offline | RAM/VRAM per model | No LAN bind by default; pairing token | Contract + fixture adapters | 1 per machine (multi-GPU later) |
| 2 | **Hardware Profiler** | Detect CPU/GPU/RAM/disk; produce `HardwareProfile` | `GET /v1/hardware` | → JSON profile | OS APIs | Degrade to CPU-only profile | Negligible | No secrets | Unit with fake sysfs/WMI | In-process |
| 3 | **Model Registry** | Catalog installed/available models + caps | `GET/PUT /v1/models` | Manifest ↔ disk index | Filesystem | Missing model → clear error | Disk index | Path allowlist | Unit + golden manifests | In-process |
| 4 | **Model Installer** | Download/verify/install/remove weights | `POST /v1/models/install` | URL/checksum → files | Registry, network | Abort incomplete; no corrupt claim | Disk/bandwidth | Checksums; no arbitrary exec | Integration with fixture tarball | Sequential installs |
| 5 | **Runtime Adapters** | llama.cpp / Ollama / ONNX / OpenAI-compat local servers | Adapter SPI | Messages → Completion | Profiler, residency | Adapter fail → Fallback Manager | Per-backend | Sandbox subprocess | Fake adapter tests | One active adapter set |
| 6 | **Resource Scheduler** | Queue local jobs; concurrency by VRAM/RAM | Internal queue API | Job → scheduled run | Profiler | Backpressure; reject overload | CPU | Quotas per user | Unit scheduler | In-process queues |
| 7 | **Model Residency Manager** | Load/unload/pin models; TTL | Internal | model_id → resident | Adapters, profiler | OOM → unload LRU | VRAM | Max loaded models | Unit residency | In-process |
| 8 | **AI Task Router (local)** | Choose local model for IDE requests; apply policy | `POST /v1/chat/completions` (local) | Task → route | Registry, scheduler | No model → error or Hub fallback **if allowed** | — | Policy flags | Contract tests | In-process |
| 9 | **Fallback Manager** | Local→Hub cloud or degrade; never silent | Policy decision | Decision record | Hub client optional | Explicit user/policy | — | Privacy: no silent cloud | Unit policy matrix | In-process |
| 10 | **Client Device Gateway** | **Hub-side**: register devices, leases, poll results | `/api/v1/devices/*` | Device ↔ jobs | Job Service, auth | Device offline → cloud/fail per policy | API CPU | Pairing; project allowlist | API + job tests | Horizontally with API |
| 11 | **Local AI Manager UI** | IDE webview/settings for models/hardware/status | Extension commands | User actions → Runtime | Extension + loopback | UI down ≠ Runtime down | — | No cloud keys in UI | Extension unit | N/A |
| 12 | **Evaluation Engine** | Local quality/latency smoke on install | `POST /v1/evals/run` | Cases → scores | Adapters | Fail install gate optional | CPU/GPU brief | Offline fixtures | Deterministic fixtures | In-process |
| 13 | **Cost Optimizer** | Estimate local energy/time vs Hub $ | `GET /v1/cost/estimate` | Task → estimate | Profiler, registry | Estimate-only; no fake billing | — | — | Unit formulas | In-process |

## Hub-side companions (not new packages unless needed)

| Piece | Placement |
|-------|-----------|
| ModelRouter `executor=device\|cloud\|mock` | `ai_hub_llm` |
| Device Gateway routes | `apps/api` + thin `packages/` module later |
| Durable inference jobs | `ai_hub_tasks` handlers `device.inference.*` |
| Budgets | Existing `BudgetGuard` — count device usage as zero $ or local cost class |

Russian: [COMPONENTS.ru.md](COMPONENTS.ru.md).
