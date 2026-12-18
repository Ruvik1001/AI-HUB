# ADR-003: Официальный MCP SDK перед расширением runtime

- **Статус:** Принято (2026-12-18)
- **Контекст:** Ручной STDIO JSON-RPC был недостаточен; официальная документация описывает Client + STDIO / Streamable HTTP / SSE / in-process.
- **Решение:** Зафиксировать `mcp>=2.3.0,<3` (проверено v2.3.0). Runtime живёт в `sdk_runtime.py`. Устаревший `stdio_runtime.py` — deprecated shim.
- **Последствия:** Цикл chat проецирует выданные MCP tools через `ToolSpec`; host capabilities sampling/elicitation выключены, пока явно не включат позже.