# PROGRESS — Prompt 09 (реальные LLM / routing / cost / evals)

| Поле | Значение |
|------|----------|
| Date (UTC) | 2026-12-18 |
| Prompt | `tmp/prompts/09_HUB_LLM_EVALS.md` / user PROMPT 09 |
| Status | **DONE_WITH_LIMITATIONS** |
| Live multi-provider tool-call matrix | **NOT RUN** (opt-in `live_llm`) |
| Push | не выполнялся (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–09 uncommitted) |

## Scope

Единые контракты провайдеров, inspectable routing, SSRF/ключи, reservation бюджетов, versioned evals, честные capabilities + admin UI без утечки ключей. Устойчивость **не** подтверждается только `LLM_MOCK=1`.

## Findings

| Пункт | Результат |
|-------|-----------|
| G-09 live matrix | **Partial** — unit PASS; live **NOT RUN** |
| «Available» без ключей | **Mitigated** — `configured` + `adapter_ready` |
| Anthropic через OpenAI-compat | **Не заявлен** |
| Маркетинг-скоры с mock eval | **Запрещены** |

## Implemented

- contracts / safety / reservation / providers / router / evals v1
- BudgetGuard reserve; chat reservation
- API providers + routing/plan; UI Usage/Models без raw keys
- Docs EN/RU; G-09 / matrix обновлены

## Tests

| Команда | Результат |
|---------|-----------|
| `pytest tests/test_llm_providers.py -q` | **10 passed, 1 skipped** (`live_llm`) |
| Live provider matrix | **NOT RUN** |

## Known limitations

- Не все каталожные провайдеры в default chain
- Streaming UX не GA
- Reservation process-local (multi-worker — отдельная работа)
- Live tool-call correctness **NOT VERIFIED**

## Next

Prompt **10**. Опционально: private CI с `live_llm`.
