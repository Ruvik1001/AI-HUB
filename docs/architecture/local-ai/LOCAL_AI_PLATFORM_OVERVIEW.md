# Local AI Platform — overview (Stage 1 / design)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-19 |
| Status | **DESIGN ONLY** — no mass implementation in this stage |
| Repos | AI-HUB (Platform) + AI-HUB-IDE |
| Prerequisite | Prompts 00–24 service architecture (modular monolith + worker pools) |

Russian: [LOCAL_AI_PLATFORM_OVERVIEW.ru.md](LOCAL_AI_PLATFORM_OVERVIEW.ru.md).

---

## 1. Existing map (factual)

### Platform (AI-HUB)

| Component | Today | Local AI relevance |
|-----------|-------|--------------------|
| API FastAPI | Control plane; chat/tools in-process | Must **not** run GPU/CPU models |
| `ai_hub_llm` ModelRouter | OpenAI-compat chain; tiers; budgets; circuit breaker | **Extend** with device/local executor — do not fork a second router |
| Providers | RouterAI, QCode, OpenRouter, LiteLLM, **Ollama/vLLM** (`privacy_local`) | Ollama/vLLM today = API-host loopback, **not** user PC |
| Job Service / ARQ | PG SoT + Redis delivery; worker roles | **Reuse** for Hub→device leased inference jobs |
| `local_jobs` + IDE bridge | Poll for `local_*` FS/shell tools | Pattern for heartbeat/claim; **not** inference today |
| `local-bridge` CLI | FS protocol v1; `shell:false` `mcp:false` | Keep FS-only; do **not** stuff LLM into it |
| Auth / hub / projects | JWT, hub_id, budgets | Device pairing binds user+hub+projects |

### IDE (AI-HUB-IDE)

| Component | Today | Local AI relevance |
|-----------|-------|--------------------|
| Code-OSS overlay | Pin 1.151.0; no full tree in git | Host only |
| `extensions/ai-hub` | Chat, SecretStorage, bridge poll, setup wizard | **UI + Hub client**; must not host models |
| Extension Host | Runs extension JS | Crash domain ≠ inference |
| Distribution | Overlay; desktop installers unclaimed | Local Runtime ships as **sidecar** binary/installer piece later |

### Gaps / contradictions to resolve before build

1. Catalog `ollama`/`vllm` on Hub ≠ workstation Local Runtime — naming must not confuse operators.  
2. Device jobs are in-memory+Redis for tools; Hub-assigned **inference** needs durable lease (PG) like Job Service.  
3. Extension Host must not own model lifecycle.  
4. No public inbound ports on user machines for inference.

---

## 2. Goal

Add a **Local Inference Runtime** on the user/device machine that:

- Serves IDE-local and Hub-assigned AI tasks when policy allows.  
- Isolates failures from IDE, API, and workers.  
- Integrates with existing ModelRouter / budgets / jobs / auth.  
- Never duplicates Hub business logic or MCP/agent orchestration inside the runtime.

---

## 3. Target topology (high level)

```mermaid
flowchart TB
  subgraph user_pc [User machine]
    IDE[AI-HUB IDE / Extension]
    LAM[Local AI Manager UI]
    LIR[Local Inference Runtime process]
    Models[(Model files)]
    IDE -->|loopback auth| LIR
    LAM -->|loopback| LIR
    LIR --> Models
  end
  subgraph hub [AI-HUB Platform]
    API[API]
    MR[ModelRouter]
    Jobs[Job Service]
    DGW[Client Device Gateway]
    API --> MR
    API --> Jobs
    Jobs --> DGW
  end
  LIR -->|outbound HTTPS long-poll / WS| DGW
  IDE -->|HTTPS JWT| API
  MR -->|cloud providers| Cloud[Cloud LLM APIs]
  MR -->|route device| Jobs
```

**Who assigns work:** Hub **Job Service + ModelRouter** decide cloud vs device. Local Runtime only executes leased work or local IDE requests under policy.

---

## 4. Two connection scenarios

### A — IDE-local (no Hub round-trip for tokens)

User prompt in IDE → Extension asks Local Runtime (loopback) → local model → result in chat UI.  
Hub may still receive **metadata** (usage summary) if policy requires; prompts stay local when `privacy_local` / offline mode.

### B — Hub agent offload

Server agent needs private/cheap local capacity → ModelRouter selects `executor=device` → Job Service creates durable job → Device Gateway waits for **outbound** poll from Runtime → lease + payload → Runtime runs → result POST → Hub continues agent.

Details: [DATA_FLOW.md](DATA_FLOW.md), [SECURITY_MODEL.md](SECURITY_MODEL.md).

---

## 5. Component packing (anti-microservice)

| Process | Modules inside |
|---------|----------------|
| **Local Inference Runtime** (one OS process) | Hardware Profiler, Model Registry, Installer, Runtime Adapters, Resource Scheduler, Residency Manager, Local Task Router, Fallback Manager, Evaluation Engine, Cost Optimizer (local estimates) |
| **Hub API / packages** | Client Device Gateway (API + jobs), ModelRouter extension, policy |
| **IDE Extension** | Local AI Manager **UI** only (webview/commands); talks to Runtime via loopback |

Do **not** create 13 Docker microservices for local AI.

---

## 6. Stage gate

Stage 1 ends when:

- [x] AS-IS map written  
- [x] Components / data flow / security / failure modes / plan / ADRs written  
- [x] Contracts sketched (no contradictory dual routers)  
- [ ] Implementation starts only in later Local AI stages  

See [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).
