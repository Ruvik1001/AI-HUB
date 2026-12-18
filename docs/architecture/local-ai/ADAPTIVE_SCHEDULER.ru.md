# Adaptive Resource Scheduler и Model Residency (Этап 6)

Внутри Local Inference Runtime: `ai_hub_local_runtime.scheduler` + `residency`.

Выбор локальной модели по Resource Snapshot и Memory Estimator (не только по числу параметров). Политики Auto / Performance / Economy / Privacy First / Manual / Cloud Only. Privacy First никогда не уходит в облако. Резервирование RAM/VRAM без overcommit. Residency: leases, idle timeout, eviction, hysteresis, запрет выгрузки во время генерации, деградация при memory pressure.

Канон: [ADAPTIVE_SCHEDULER.md](ADAPTIVE_SCHEDULER.md).
