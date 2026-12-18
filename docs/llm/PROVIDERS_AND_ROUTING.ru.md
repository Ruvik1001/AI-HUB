# LLM провайдеры, маршрутизация, бюджеты, evals

Честный контракт ModelRouter (Prompt 09). Устойчивость **нельзя** подтверждать только `LLM_MOCK=1`.

## Поддерживаемые адаптеры (OpenAI-compatible chat)

| Провайдер | В цепочке router когда | Tools | Vision | Заметки |
|-----------|------------------------|-------|--------|---------|
| RouterAI | `ROUTERAI_API_KEY` | да | да (зависит от модели) | Основной cloud |
| QCode | `QCODE_API_KEY` | да | **нет** | Fallback для кода |
| OpenRouter | `OPENROUTER_API_KEY` | да | да (зависит от модели) | Опционально |
| LiteLLM gateway | `LITELLM_API_KEY` + base | да | зависит от gateway | Local HTTP допустим |
| Ollama | `OLLAMA_BASE_URL` | да | нет (каталог) | `privacy_local`; без тихого fallback в cloud |
| vLLM | `VLLM_BASE_URL` | да | по каталогу | `privacy_local` |
| Anthropic | ключ может быть задан | — | — | Только каталог — native API **не** в OpenAI-compat chat |
| OpenAI / DeepSeek / Groq | каталог | — | — | Честность capabilities; не в default `_provider_chain` |

Ключи только на сервере (env). API отдаёт **отпечатки**, не секреты. Логи редактируют Bearer/sk-/gho_/ghp_.

## Контракты

- Маршрутизация: `plan_routing` / `RoutingDecision` — модель, причина, capabilities, оценка стоимости, fallback, privacy.
- Capabilities: `GET /api/v1/providers` и `product/capabilities.providers` — `configured` + `adapter_ready`.
- Retry только на transient (429/502/503/504); circuit breaker.
- SSRF: валидация base URL; metadata/private IP запрещены.
- Нет usage от провайдера → `usage_missing` / оценка, без выдуманного billing.

## Бюджеты

- Daily/monthly на user + hub (+ опционально project).
- Reservation до chat; commit после ledger; release при abort.
- Soft/hard alerts; `max_concurrent_per_user`.

## Evals

- Датасет: `packages/llm/evals/v1/cases.yaml`.
- Mock fixtures — контрактные проверки; **`marketing_claim_allowed: false`**.
- Live: `AIHUB_LLM_EVAL_LIVE=1` + ключи; маркер `live_llm` — **не обязателен в public CI**.

## Admin / UI

- Usage: spend + reserved + диагностика без ключей.
- Models: configured / adapter ready / limitations.
- Inspect: `GET /api/v1/llm/routing/plan`.
