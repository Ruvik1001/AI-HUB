# Реестр коммерческих пробелов (Commercial gap register)

Канон (полная таблица G-01…G-18): [`COMMERCIAL_GAP_REGISTER.md`](COMMERCIAL_GAP_REGISTER.md).

Baseline: Platform `e2229db` · IDE `b2494fc` · 2026-12-18.

## Корзины

### P0 — security / data-loss
- **G-01** Multi-tenant RLS/ops role proof — **Fixed (dedicated)**; shared unsupported  
- **G-02** Ops incidents PG persist Partial; multi-proc/live — NOT RUN  
- **G-03** Restore drill — **Partial** (harness готов; live evidence NOT RUN)  

### P1 — core workflows
- **G-04/G-05** GitHub/coding agent + `echo` debt  
- **G-06** `local_run` shell-string + env inherit  
- **G-07** Durable jobs: envelope/lease/fence/DLQ/UI готовы; live ARQ kill/restart drill — NOT RUN
- **G-04** Coding agent: fixture sandbox+test gate+draft PR; live GH/LLM — NOT RUN
- **G-10** Artifacts: structural+honesty; visual_qa_ready только с LO; live LO CI — NOT RUN
- **G-08** MCP live container E2E — Partial  
- **G-09** LLM contracts/routing/budgets — Partial (live matrix NOT RUN)  
- **G-11** Skills lifecycle/evals Partial; live chat E2E — NOT RUN
- **G-12/G-13** IDE Electron build + signing/publish  

### P2 / P3
- Deploy rehearsal; **G-15** IDE↔Platform E2E — **Partial**; **G-21** OSS community — **Partial** (docs/templates PASS; live screenshots / Cosign / trademark UNVERIFIED|NOT RUN); SLO; local-bridge; macOS/ARM  

Закрытие gap: только с SHA + уровнем evidence; docs-only ≠ Fixed.
