# PROGRESS — Local AI Platform Stage 6 (Adaptive Scheduler & Residency)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-19 |
| Status | **DONE** |
| Package | `ai_hub_local_runtime.scheduler` + `residency` |

## Delivered

- Adaptive model selection from Resource Snapshot + Memory Estimator + policies
- Observation-corrected memory estimates (not parameter count alone)
- Mandatory 32 GiB → 28 GiB large → Docker 21 GiB → compact scenario (automated)
- Model Residency Manager: leases, idle TTL, eviction, hysteresis, no mid-gen unload, pressure degradation, fault recovery
- Centralized reservations with priority, bounded queue, timeout, no overcommit
- Policies: Auto, Performance, Economy, Privacy First, Manual, Cloud Only; user max memory fraction
- Loopback API: `/v1/schedule/select|policy|status`
- Simulated RAM profiles 4/8/16/32/64 GiB + GPU VRAM sim (no physical hardware required)

## Evidence

```text
.venv\Scripts\python.exe -m pytest tests/test_adaptive_scheduler.py tests/test_hardware_profiler.py tests/test_model_registry.py tests/test_local_runtime_unit.py -q
→ 55 passed (2026-12-19)
```
