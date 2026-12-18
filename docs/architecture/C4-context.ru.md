# C4 — Контекст системы

AI-HUB — self-hosted control plane ИИ для команды: пользователи и клиенты IDE/web/bot обращаются к одному Hub; Hub вызывает LLM-провайдеров, MCP-серверы и опциональные SaaS-коннекторы под политикой.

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

**Граница доверия:** Hub никогда не считает вывод LLM/MCP источником полномочий. Grants и политика повторно проверяются перед побочными эффектами.