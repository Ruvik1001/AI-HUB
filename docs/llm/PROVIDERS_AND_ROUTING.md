# LLM providers, routing, budgets, evals

Honest contract for ModelRouter (Prompt 09). Resilience is **not** proven by `LLM_MOCK=1` alone.

## Supported adapters (OpenAI-compatible chat path)

| Provider | In router chain when | Tools | Vision | Notes |
|----------|----------------------|-------|--------|-------|
| RouterAI | `ROUTERAI_API_KEY` | yes | yes (model-dependent) | Primary cloud |
| QCode | `QCODE_API_KEY` | yes | **no** | Coding fallback |
| OpenRouter | `OPENROUTER_API_KEY` | yes | yes (model-dependent) | Optional |
| LiteLLM gateway | `LITELLM_API_KEY` + base | yes | gateway-dependent | Local HTTP allowed |
| Ollama | `OLLAMA_BASE_URL` | yes | no (catalog) | `privacy_local`; no silent cloud fallback |
| vLLM | `VLLM_BASE_URL` | yes | catalog default | `privacy_local` |
| Anthropic | key may be set | — | — | **Catalogued only** — native API **not** wired through OpenAI-compat chat |
| OpenAI / DeepSeek / Groq | catalog | — | — | Listed for capability honesty; not in default `_provider_chain` unless added |

Keys stay server-side (env). APIs expose **fingerprints only**, never raw secrets. Logs redact Bearer/sk-/gho_/ghp_.

## Contracts

- Normalized routing via `plan_routing` / `RoutingDecision`: selected model, reason, required capabilities, estimate, fallback chain, privacy policy.
- Stage 7: `TaskRouter`, `InferencePrivacyPolicy`, `FallbackOrchestrator`, `SideEffectGuard`, `CostOptimizer`, `ModelEvaluationEngine` — see [TASK_ROUTER.md](../architecture/local-ai/TASK_ROUTER.md).

- Capability discovery: `GET /api/v1/providers` and `product/capabilities.providers` use `configured` + `adapter_ready` (not catalog-only availability).
- Transient retry: 429/502/503/504 once; circuit breaker after repeated failures.
- SSRF: user/env base URLs validated (`validate_provider_base_url`); metadata/private IPs blocked; loopback only for local providers.
- Missing provider usage: `usage_missing` / estimated cost — never invent provider billing.

## Budgets

- Per-user daily/monthly + hub monthly (+ optional project monthly).
- Reservation before chat; commit after ledger write; release on abort — reduces concurrent overspend races.
- Soft/hard alert thresholds; concurrency cap `max_concurrent_per_user`.

## Evals

- Dataset: `packages/llm/evals/v1/cases.yaml` (versioned).
- Mock fixtures are deterministic contract checks — **`marketing_claim_allowed: false`**.
- Live: `AIHUB_LLM_EVAL_LIVE=1` + real keys; marker `live_llm` — **never required in public CI**.

## Admin / UI

- Usage page: spend + reserved + provider diagnostics without keys.
- Models page: configured / adapter ready / limitations.
- Inspect: `GET /api/v1/llm/routing/plan`.

Russian: [PROVIDERS_AND_ROUTING.ru.md](PROVIDERS_AND_ROUTING.ru.md).
