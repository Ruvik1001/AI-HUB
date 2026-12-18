# PROGRESS — Prompt 09 (Real LLM providers / routing / cost / evals)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | `tmp/prompts/09_HUB_LLM_EVALS.md` / user PROMPT 09 |
| Status | **DONE_WITH_LIMITATIONS** |
| Live multi-provider tool-call matrix | **NOT RUN** (opt-in `live_llm` / `AIHUB_LLM_EVAL_LIVE=1`) |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–09 uncommitted) |

## Scope

Unified provider contracts, inspectable routing, SSRF/key hygiene, budget reservation, versioned evals, honest capabilities + admin UI without key leakage. Resilience **not** claimed from `LLM_MOCK=1` alone.

## Findings

| Item | Result |
|------|--------|
| G-09 live provider matrix | **Partial** — contracts/unit PASS; live **NOT RUN** |
| Catalog-only “available” providers | **Mitigated** — `configured` + `adapter_ready` |
| Anthropic via OpenAI-compat chat | **Not claimed** — native API not wired |
| Marketing scores from mock evals | **Blocked** — `marketing_claim_allowed: false` |

## Implemented

- `contracts.py` — capabilities, RoutingDecision, error classification, usage honesty
- `safety.py` — SSRF base URL validation, secret redaction, key fingerprints
- `reservation.py` — concurrent budget holds + concurrency count
- `providers.py` — truthful catalog/status, circuit breaker, limitations
- `router.py` — plan_routing, capability-aware chain, transient retry, OpenRouter/Ollama/vLLM, privacy no silent cloud fallback
- `evals/` v1 YAML + `evals.py` runner (mock fixtures; live opt-in)
- BudgetGuard reserve/commit; chat wires reservation
- API: `/api/v1/providers`, `/api/v1/llm/routing/plan`; product capabilities includes provider status
- UI: Usage + Models show diagnostics without raw keys
- Docs: `docs/llm/PROVIDERS_AND_ROUTING.md` (+ru); G-09 / matrix / features updated

## Tests

| Command | Result |
|---------|--------|
| `pytest tests/test_llm_providers.py -q` | **10 passed, 1 skipped** (`live_llm`) |
| Live provider keys + streaming cancellation matrix | **NOT RUN** |

## Security impact

- SSRF blocks metadata/private bases; local HTTP only for privacy_local adapters
- Keys server-side; fingerprints only in API/UI; logs redact secrets
- Prefer-local does not silently fall back to cloud

## Migration

- Set provider keys via env (`ROUTERAI_API_KEY`, `QCODE_API_KEY`, `OPENROUTER_API_KEY`, …)
- Optional local: `OLLAMA_BASE_URL` / `VLLM_BASE_URL`
- Live evals: `AIHUB_LLM_EVAL_LIVE=1` + keys (never required in public CI)
- Treat mock eval pass ≠ production quality SLO

## Known limitations

- Anthropic / direct OpenAI / DeepSeek / Groq catalogued but not all in default router chain
- Streaming UX still not GA
- Live tool-call correctness across providers **NOT VERIFIED**
- Reservation store is process-local (multi-worker needs Redis/shared store for hard race-proof)

## Next

Prompt **10**. Optional: CI job with secrets for `live_llm` on a private runner.
