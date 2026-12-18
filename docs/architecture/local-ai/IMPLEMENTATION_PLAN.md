# Local AI — implementation plan (staged)

**Stage 1 (this document set):** design only — **DONE** when ADRs accepted.

Do not start Stage 2 until contracts below are reviewed (no dual ModelRouter, no inference in Extension Host/API).

## Contracts to freeze before code

| Contract | Draft owner | Notes |
|----------|-------------|-------|
| Loopback OpenAI-compat subset | Runtime | `/v1/chat/completions`, `/v1/models`, `/v1/hardware` |
| Device Gateway API | Hub | pair, heartbeat, claim, result, revoke |
| ModelRouter executor enum | `ai_hub_llm` | `cloud` \| `device` \| `mock` |
| Job handler `device.inference.chat` | `ai_hub_tasks` | Durable lease |
| Extension ↔ Runtime | IDE | loopback + token; capability discovery |

## Phased build (later prompts)

| Phase | Deliverable | Depends |
|-------|-------------|---------|
| **L2** | Runtime skeleton + hardware profile + fake adapter + loopback API + unit tests | Stage 1 |
| **L3** | Model registry/installer (fixture weights) + residency | L2 |
| **L4** | Real adapter (e.g. llama.cpp or Ollama **as subprocess managed by Runtime**, not Hub) | L3 |
| **L5** | IDE Local AI Manager UI + Scenario A path | L2+ |
| **L6** | Hub Device Gateway + durable jobs + Scenario B | L2 + Job Service |
| **L7** | Fallback policies, evals, cost estimates, E2E | L5–L6 |
| **L8** | Packaging with IDE/Runtime installers (when desktop claimed) | L4+ |

## Backend changes (planned, not done)

- Extend ModelRouter routing decision with `executor`  
- New API routes under `/api/v1/devices`  
- Handler registration for device inference  
- **Clarify** Hub `ollama`/`vllm` providers as **server-colocated** vs **device**  

## IDE changes (planned, not done)

- Commands/webview for Local AI Manager  
- Detect Runtime health on loopback  
- Prefer local route when policy + Runtime ready  
- Keep bridge FS path unchanged  

## Risks & mitigations

| Risk | Mitigation |
|------|------------|
| Scope explosion into 13 services | Single Runtime process (ADR-001-local) |
| Confuse Hub Ollama with device | Naming + docs + separate executor |
| Extension Host OOM | Never load models there |
| Weak device auth | Pairing + revoke + project scope |
| Fake “local success” | No mock-only production path; fixtures labeled |

## Test plan (later)

- Unit: profiler fake, router policy, residency LRU, fallback matrix  
- Contract: loopback OpenAPI subset; device claim/result schema  
- Integration: Runtime + fixture adapter; Hub job lease with fake device client  
- E2E: IDE Scenario A; Hub Scenario B with disposable Runtime  
- Chaos: kill Runtime mid-lease  

Russian: [IMPLEMENTATION_PLAN.ru.md](IMPLEMENTATION_PLAN.ru.md).
