# AI Task Router, Fallback & Privacy (Stage 7)

Hub-side in `ai_hub_llm` — **extends** ModelRouter (ADR-002), does not fork a second router.

## Task Router

`TaskRouter` combines:

- Deterministic complexity from input size, context, quality profile, capabilities
- Task profiles (`TaskRequirements`)
- Evaluation Engine aggregate scores (multi-category)
- Measured cost/latency signals
- Privacy policy
- Optional AI complexity hint (**capped ≤15% weight**, never sole authority)

## Privacy policies

`InferencePrivacyPolicy`: Local Only, Local Preferred, Cloud Preferred, Cloud Only, Per Project, Per Task.

- **Local Only** — never external inference
- **Local Preferred** — cloud only with explicit `allow_cloud_fallback`
- **Restricted** data classification — forces Local Only (no cloud by default)
- Diagnostic logs: `SafeLogFields` — no prompts, tokens, or private code

## Fallback

`FallbackOrchestrator`: bounded attempts, per-provider cap, cycle detection, hop trace (`memory`, `timeout`, `invalid_json_schema`, `provider_unavailable`, …).

## Side effects

`SideEffectGuard` separates inference retries from external tools (payments, PRs, writes). Idempotency keys; checkpoint patch aligns with `TaskService` `side_effect_pending` / `resume_safe`.

## Cost Optimizer

`CostOptimizer`: estimated vs **confirmed** spend/savings; analytics by project, user, agent, task type, model, provider, period.

## Evaluation Engine

`ModelEvaluationEngine` + versioned datasets `evals/v1`, `evals/v2` (classification, extraction, structured_output, summarization, coding, tool_calling, routing, reasoning). Model pick via multi-category scorecard — not a single test or file size.

Russian: [TASK_ROUTER.ru.md](TASK_ROUTER.ru.md).
