# Resource Scheduling

Components (Runtime process):

- **Hardware Profiler** + Resource Snapshot + memory pressure
- **Memory Estimator** (disk/quant/KV — corrected by observations)
- **Adaptive Scheduler** + policies (Auto, Performance, Economy, Privacy First, Manual, Cloud Only)
- **Residency Manager** (leases, idle TTL, hysteresis, no mid-gen unload)
- **Reservations** (bounded queue, no overcommit)

APIs: `/v1/schedule/select|policy|status`, `/v1/hardware/*`.

Isolation (Stage 10): concurrent inference gate, input bounds, inference timeout, max child processes.

Details: [architecture/local-ai/ADAPTIVE_SCHEDULER.md](../architecture/local-ai/ADAPTIVE_SCHEDULER.md).
