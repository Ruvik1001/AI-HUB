# Local AI Platform — Failure Modes (Stage 10)

Defined behaviour per component. Goal: **engine/Runtime faults must not crash IDE or Hub API**.

| Failure | Component | Behaviour |
|---------|-----------|-----------|
| Local Runtime process crash | IDE Local AI Manager | Detect via `/ready` / reconnect; show offline; no Extension Host inference |
| Inference engine crash (Ollama/llama/fixture) | Runtime ProcessManager + Residency | Child exit isolated; mark faulty / clear residency; API stays up; chat → 4xx/5xx |
| OOM / memory pressure | Profiler + Residency + Isolation | Budget reject **507**; critical pressure evicts idle models; no mid-gen unload |
| Network loss (cloud providers) | ModelRouter / FallbackOrchestrator | Retry bounded chain; privacy may forbid cloud; side-effect guard skips re-exec |
| Backend / Hub unavailable | Device Gateway + IDE | Device keeps outbound reconnect; Hub tasks fail closed; local chat still uses Runtime |
| Corrupted model weights | Registry checksum + residency | Install fails checksum; load failure → `model_marked_faulty` |
| Disk full | Boot + registry | `ready=false` on low disk; install refuses; storage APIs surface free bytes |
| GPU failure / missing VRAM | Budget + scheduler | Fit gate fails; Economy / CPU models preferred; no silent cloud |
| CPU overload | Isolation concurrency + queue | Bounded concurrent inferences; **429** `queue_full` |
| Host sleep / resume | IDE + Runtime | Client reconnect; Runtime re-health; stale leases expire |
| IDE restart | Extension | Re-read secret / mint token; loopback URL guard; Manager reconnect |
| Inference timeout | Isolation `inference_timeout_sec` | **504** `inference_timeout`; metrics `inference_error` |
| Auth / origin failure | SecurityMiddleware | **401** / **403**; rate limit **429** |
| Tools in Runtime chat | Privilege gate | **403** `tools_forbidden_on_local_runtime` |
| Catalog SSRF / zip-slip | Registry security | `RegistrySecurityError` → **400** |
| Process argv injection | ProcessManager | `ProcessPolicyError`; no `shell=True` |

## Isolation summary

```
IDE ──loopback──▶ Local Runtime ──child──▶ Engine
Hub ──outbound──▶ Device Gateway claim/lease (opt-in)
```

A crash anywhere on the right must not terminate the left.
