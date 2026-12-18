# Local AI Platform architecture

Stage 1 design + Stage 2 public contracts.

| Doc | Purpose |
|-----|---------|
| [LOCAL_AI_PLATFORM_OVERVIEW.md](LOCAL_AI_PLATFORM_OVERVIEW.md) | AS-IS map + target |
| [COMPONENTS.md](COMPONENTS.md) | 13 logical components |
| [DATA_FLOW.md](DATA_FLOW.md) | Scenarios A/B |
| [SECURITY_MODEL.md](SECURITY_MODEL.md) | Trust zones |
| [FAILURE_MODES.md](FAILURE_MODES.md) | Degradation |
| [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) | L2+ phases + contracts |
| [CONTRACTS.md](CONTRACTS.md) | Stage 2: InferenceProvider, TaskRequirements, ModelDescriptor, negotiation |
| [RUNTIME.md](RUNTIME.md) | Stage 3: Local Inference Runtime process, adapters, loopback API |
| [HARDWARE_PROFILER.md](HARDWARE_PROFILER.md) | Stage 4: RAM/CPU/GPU, budget, Resource Snapshot stream |
| [MODEL_REGISTRY.md](MODEL_REGISTRY.md) | Stage 5: catalog, safe install, storage |
| [ADAPTIVE_SCHEDULER.md](ADAPTIVE_SCHEDULER.md) | Stage 6: selection, estimator, residency, reservations |
| [TASK_ROUTER.md](TASK_ROUTER.md) | Stage 7: task router, fallback, privacy, cost, evals |
| [DEVICE_GATEWAY.md](DEVICE_GATEWAY.md) | Stage 8: pairing, outbound leases, resource policies |
| [LOCAL_AI_MANAGER.md](LOCAL_AI_MANAGER.md) | Stage 9: IDE Local AI Manager (loopback client) |
| [ADR/](ADR/) | Decisions |

IDE companion note: [AI-HUB-IDE `docs/local-ai-pointer.md`](../../../../AI-HUB-IDE/docs/local-ai-pointer.md) (if present).
