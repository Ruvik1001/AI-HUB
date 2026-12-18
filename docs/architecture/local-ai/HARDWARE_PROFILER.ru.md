# Hardware Profiler (Этап 4)

Внутри Local Inference Runtime (`ai_hub_local_runtime.profiler`).

Неизвестные метрики → `unknown`, без выдуманных GPU/VRAM. Cgroup учитывается. Бюджет вычитает резервы ОС/IDE/runtime/контекста. Поток `ResourceSnapshot` и переоценка перед задачей.

Канон: [HARDWARE_PROFILER.md](HARDWARE_PROFILER.md).
