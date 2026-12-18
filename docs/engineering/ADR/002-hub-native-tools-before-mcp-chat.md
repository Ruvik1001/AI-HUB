# ADR-002: Hub-native tools first; MCP as adapter

- **Status:** Accepted (2026-12-18 audit)
- **Context:** MCP manager exists (REST + optional STDIO) but is not wired into `chat.py`. PC workspace access already works via VS Code `local_*` device jobs.
- **Decision:** Treat MCP as a protocol adapter into a future Unified Tool Registry. Do not block coding/docs value on MCP-in-chat. Keep filesystem MCP off the API container for user disks.
- **Consequences:** Product docs must say MCP is experimental until registry+grants+chat inject ship; local bridge remains primary IDE path.
