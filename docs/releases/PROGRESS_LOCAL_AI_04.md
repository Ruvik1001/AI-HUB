# PROGRESS — Local AI Platform Stage 4 (Hardware Profiler)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-19 |
| Status | **DONE** |
| Package | `ai_hub_local_runtime.profiler` |

## Delivered

- RAM: total/available/free/used, swap/pagefile, Windows commit, Linux PSI/cgroup, pressure
- CPU: model/cores/arch/load/instructions (safe subset), cgroup quota
- GPU: NVIDIA CUDA (nvidia-smi), AMD ROCm (best-effort), Apple Metal unified; unknown when unverified
- `ResourceMonitor` stream + significant-change detection (RAM/VRAM/cgroup/pressure)
- Conservative `ModelFitBudget` deductions; chat path refreshes snapshot before tasks
- API: `/v1/hardware`, `/snapshot`, `/budget`, `/stream`
- Tests: injectable collectors + live platform smoke (no GPU required)

## Evidence

```text
.venv\Scripts\python.exe -m pytest tests/test_hardware_profiler.py tests/test_local_runtime_unit.py tests/test_local_runtime_integration.py -q
→ 27 passed, 1 skipped (2026-12-19)
```
