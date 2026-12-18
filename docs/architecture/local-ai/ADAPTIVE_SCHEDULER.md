# Adaptive Resource Scheduler & Model Residency (Stage 6)

Inside Local Inference Runtime: `ai_hub_local_runtime.scheduler` + `residency`.

Central component for Local AI: pick a safe local model from a live Resource Snapshot, reserve memory, and manage loaded residents without thrashing.

## Selection (not param-count alone)

Before each task:

1. Refresh Resource Snapshot (RAM/VRAM, pressure, cgroup limits, GPU backend).
2. Apply user `max_memory_fraction` and existing reservations.
3. Estimate peak memory (weights, quantization, KV/context, runtime, buffers, offload).
4. Filter incompatible runtimes / capabilities / over-budget models.
5. Score by `quality_by_task` + policy (Auto / Performance / Economy / Privacy First / Manual / Cloud Only).
6. Hysteresis: keep the previous model when the score/RAM gap is small.

Cloud Fallback is suggested only when policy allows it. **Privacy First never clouds.**

## Memory Estimator

`MemoryEstimator` combines formulas + catalog metadata, then corrects with local observations keyed by model version, quantization, runtime, and context. Uncertainty adds a conservative pad.

## Model Residency Manager

- Leases, idle timeout, max concurrent loaded models
- Eviction of idle residents; **no unload mid-generation** (unless force)
- Hysteresis against rapid churn under normal pressure
- Critical pressure: controlled degradation (evict idle, clear residency after runtime fault)
- Runtime crash clears residency bookkeeping — Runtime process stays up

## Concurrent access

`ResourceReservations`: centralized RAM/VRAM budget, priority waiters, bounded queue, lease TTL, timeout/backpressure, generation flags. Sum of leases cannot exceed the budget.

## Loopback API

- `POST /v1/schedule/select` — plan from catalog/installed + live snapshot
- `POST /v1/schedule/policy` — set policy / memory fraction / manual model
- `GET /v1/schedule/status` — policy, reservations, residency

## Simulation

`simulate_snapshot(...)` supports RAM profiles and optional GPU VRAM without physical hardware. Mandatory scenario: 32 GiB host, 28 GiB → large model; Docker shrink to 21 GiB → compact.

Russian: [ADAPTIVE_SCHEDULER.ru.md](ADAPTIVE_SCHEDULER.ru.md).
