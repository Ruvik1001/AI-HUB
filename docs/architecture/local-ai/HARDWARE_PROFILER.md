# Hardware Profiler (Stage 4)

Lives **inside** Local Inference Runtime (`ai_hub_local_runtime.profiler`).

## Outputs

| Type | Role |
|------|------|
| `ResourceSnapshot` | Point-in-time RAM/CPU/GPU/disk + sequence |
| `ModelFitBudget` | Usable RAM/VRAM after reserves (never “all available”) |
| `ResourceMonitor` | Interval + change stream; refresh before each task |

## Honesty rules

- Unknown metrics stay `null` / `"unknown"` — never invented VRAM/GPU.
- Apple Silicon: Metal + `unified_memory=true`; discrete VRAM fields unknown; fit uses system available RAM.
- cgroup v1/v2 caps available (Docker shrink scenario).
- Contradictory available>total → clamp + `conservative=true`.

## Budget deductions

system reserve (≥2 GiB or 10%+), active tasks, inference reserve, KV/context estimate, runtime overhead, IDE/OS headroom. Higher reserves when pressure warn/critical/unknown.

## API

- `GET /v1/hardware` — full profile (refreshes)
- `GET /v1/hardware/snapshot`
- `POST /v1/hardware/budget`
- `GET /v1/hardware/stream` — SSE Resource Snapshot stream
- `POST /v1/chat/completions` always refreshes snapshot; optional `required_ram_mb` gate → HTTP 507

Russian: [HARDWARE_PROFILER.ru.md](HARDWARE_PROFILER.ru.md).
