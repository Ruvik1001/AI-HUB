# Local AI Platform — публичные контракты (Этап 2)

Агенты и сервисы Hub зависят от этих типов — **не** от имён Ollama, llama.cpp, vLLM или SDK облака.

| Контракт | Путь пакета | Роль |
|----------|-------------|------|
| `InferenceProvider` | `ai_hub_llm.inference.provider` | Единый generate / chat / stream / tools / structured / cancel / health / capabilities |
| `TaskRequirements` + профили | `ai_hub_llm.inference.task_requirements`, `.profiles` | Типизированные требования + именованные профили с конкретными полями |
| `ModelDescriptor` | `ai_hub_llm.inference.model_descriptor` | Каталог; **measured** отдельно от **quality** |
| Negotiation | `ai_hub_llm.inference.negotiation` | `LOCAL_AI_API_VERSION`, согласование/отказ/деградация capabilities |
| `RoutingDecision.executor` | `ai_hub_llm.contracts` | `cloud` \| `colocated_local` \| `device` \| `mock` (ADR-002) |

## Версия API

- Проводная версия: `LOCAL_AI_API_VERSION` (`1.0.0`)
- Схема payload: `CONTRACT_SCHEMA_VERSION` (`1`)
- Расхождение major → `UnsupportedCapabilityError` / negotiation `ok=False`
- Неизвестные capability flags → **отказ** (fail-closed)

## Executor

| Значение | Смысл |
|----------|--------|
| `cloud` | Удалённые OpenAI-совместимые / vendor API |
| `colocated_local` | Ollama/vLLM на хосте Hub (`privacy_local`) |
| `device` | Local Inference Runtime на рабочей станции (отдельный OS-процесс) |
| `mock` | Только тесты/dev — не evidence для production PASS |

## Честные capabilities

Адаптер выставляет флаг только если runtime реально реализует операцию.

## Тесты

`tests/test_inference_contracts.py`.

EN: [CONTRACTS.md](CONTRACTS.md).
