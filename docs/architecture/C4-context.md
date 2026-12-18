# C4 — System Context

AI-HUB is a self-hosted team AI control plane: users and IDE/web/bot clients talk to one Hub; the Hub calls LLM providers, MCP servers, and optional SaaS connectors under policy.

```mermaid
C4Context
title AI-HUB System Context

Person(user, "Team member", "Web, VS Code, Telegram")
Person(admin, "Hub owner", "Settings, grants, lockdown")

System(hub, "AI-HUB", "Modular monolith: chat, agents, tools, artifacts, jobs")

System_Ext(llm, "LLM providers", "OpenAI-compatible gateways")
System_Ext(mcp, "MCP servers", "STDIO / HTTP tools")
System_Ext(saas, "SaaS APIs", "First-party connectors")
System_Ext(git, "Git remotes", "Project indexing")

Rel(user, hub, "HTTPS / JWT")
Rel(admin, hub, "Admin API")
Rel(hub, llm, "Chat completions + tools")
Rel(hub, mcp, "tools/list, tools/call")
Rel(hub, saas, "OAuth / webhooks")
Rel(hub, git, "clone/index")
```

**Trust boundary:** Hub never treats LLM/MCP output as authority. Grants and policy re-check before side effects.
