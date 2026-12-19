# Сервисная архитектура

Канон: [SERVICE_ARCHITECTURE.md](SERVICE_ARCHITECTURE.md). Монорепо + изоляция процессов; **MCP Gateway** — отдельный процесс при `AIHUB_MCP_EXECUTION=remote`; тяжёлые jobs — worker pools; библиотеки не равны микросервисам. Каталог: [../project-execution/SERVICE_CATALOG.ru.md](../project-execution/SERVICE_CATALOG.ru.md).
