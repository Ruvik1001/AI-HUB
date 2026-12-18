# ADR-003: Official MCP SDK before expanding runtime

- **Status:** Proposed (must decide before P1.2 implementation)
- **Context:** `stdio_runtime.py` is a hand-rolled JSON-RPC client; package `mcp` is not installed; protocol/session gaps known (per-call process, unused `list_tools`, STDIO-only).
- **Decision (pending eval):** Prefer pinning the official Python MCP SDK after reading current migration/release notes (v1→v2 breaking changes). Only keep hand-rolled client if SDK cannot meet STDIO + Streamable HTTP under our Python version within a spike ≤2 days.
- **Consequences:** No major MCP feature work without spike evidence + characterization tests against a reference server.
