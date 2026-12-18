# ADR-003: Official MCP SDK before expanding runtime

- **Status:** Accepted (2026-12-18)
- **Context:** Hand-rolled STDIO JSON-RPC was insufficient; official docs describe Client + STDIO / Streamable HTTP / SSE / in-process.
- **Decision:** Pin `mcp>=2.3.0,<3` (verified v2.3.0). Runtime lives in `sdk_runtime.py`. Legacy `stdio_runtime.py` is deprecated shim.
- **Consequences:** Chat loop projects granted MCP tools via `ToolSpec`; sampling/elicitation host capabilities stay off unless explicitly enabled later.
