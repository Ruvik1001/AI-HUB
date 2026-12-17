<!-- llm_summary: Hub evolution roadmap as cycles; next MVP C002–C003 core stability. -->

# Roadmap

Adjusted by Phase 0 audit. Master prompt themes deferred until gates.

## Near MVP (next 2–3 cycles)

| Cycle | Focus | Registry |
|-------|--------|----------|
| **C001** | Phase 0 audit docs | **done** |
| **C002** | Alembic + durable approvals/hub control | **done** (PR-001–003) |
| **C003** | Worker honesty + docs truth + ruff/CI + healthcheck | **done** (PR-006,008,010,011) |

## Phases 1–10

| Phase | Focus | First concrete work |
|-------|--------|---------------------|
| **1 Core Stability** | Schema + durable state + honesty | C002–C003 |
| **2 Security & Tenancy** | Isolation | PR-009 leak tests; SSH known_hosts PR-004; secret scan CI |
| **3 AI Core** | Orchestrator | Extract chat modules; run records; classifier cascade |
| **4 Agents/Skills/MCP** | Ecosystem | Real MCP invoke or demote; skill versions |
| **5 Coding** | IDE-class | Indexer; context budget; sandbox; git PR flow |
| **6 Memory** | Knowledge | Kinds + optional vectors (Q-006) |
| **7 Interfaces** | UX | Web runs/approvals/MCP; streaming |
| **8 Commercial** | Orgs/quotas | Feature flags; billing records (no fake pay) |
| **9 Production eng** | SRE | OTel; backup runbooks; staging |
| **10 Scale** | Factory/automations | Multi-hub control only if needed |

## Explicitly parked

Temporal, K8s, SSO/MFA, payments, semantic index v1 — see open-threads.
