# C4 — Ключевые компоненты

```mermaid
flowchart LR
  subgraph API_App["apps/api"]
    ROUTERS[Routers]
    CHAT[Chat / Continuum]
  end

  subgraph Domains["packages/* facades"]
    ID[core Identity/ports]
    PROJ[projects]
    CONV[channels]
    AGENT[agents]
    LLM[llm]
    MCP[mcp_manager]
    SK[skills]
    TASK[tasks]
    ART[artifact_factory]
    INT[integrations]
    MEM[memory]
  end

  ROUTERS --> ID
  CHAT --> CONV
  CHAT --> AGENT
  CHAT --> LLM
  CHAT --> MCP
  CHAT --> SK
  CHAT --> MEM
  AGENT --> ART
  AGENT --> SK
  INT --> TASK
  TASK --> ID
```

## Матрица импортов (разрешено)

| From → | core | llm | agents | skills | artifacts | tasks | mcp | integrations |
|--------|------|-----|--------|--------|-----------|-------|-----|--------------|
| llm | ✓ | | | | | | | |
| agents | ✓ | | | ✓ | ✓ | | | |
| integrations | ✓ | | | | | ✓ | | |
| ops | ✓ | | | | | | | ✓ |
| others | ✓ | | | | | | | |

**Вертикальный срез (Prompt 10):** `tool_markup` перенесён из agents → core, чтобы **llm не импортировал agents**.