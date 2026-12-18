# ADR-002 (Local AI): Extend ModelRouter — do not fork

- **Status:** Accepted (design)
- **Context:** Hub already has `ai_hub_llm` router, tiers, budgets, provider catalog (including `privacy_local` Ollama/vLLM for **server-host** loopback).
- **Decision:** Add an `executor` dimension (`cloud` | `device` | `mock`) and device routing to existing ModelRouter. Keep server Ollama/vLLM as colocated providers.
- **Rejected:** Second parallel “LocalModelRouter” package that duplicates budgets/SSRF/circuit logic.
- **Consequences:** Clear naming in UI (“Hub-local Ollama” vs “Workstation Runtime”); single budget ledger.

Russian: [ADR-002-extend-modelrouter-not-fork.ru.md](ADR-002-extend-modelrouter-not-fork.ru.md).
