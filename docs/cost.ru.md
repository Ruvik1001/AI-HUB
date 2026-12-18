# Cost-first для команды ~5

Цель: контролируемый pay-per-token вместо пяти подписок Cursor Pro.

## Рекомендуемые ключи

| Приоритет | Провайдер | Зачем |
|---|---|---|
| 1 | **OpenRouter** | Один ключ, много моделей, проще учёт |
| 2 | DeepSeek / Gemini / Anthropic / OpenAI | Прямой биллинг при выгоде |
| 3 | Embeddings через OpenRouter или `text-embedding-3-small` | Поиск по memory |
| 4 | Local Ollama/vLLM | Нулевая API-стоимость для Ask / nano |

Ключи только в `instances/<id>/secrets.env` или через Secrets wizard. Не коммитьте.

## Тиры моделей

| Tier | Использование |
|---|---|
| `nano` | Роутер, короткий Ask |
| `cheap` | Черновики, hotfix, Debug |
| `standard` | Повседневный Agent |
| `strong` | Архитектура, security, финальный Plan — редко |
| `embed` | Memory |

## Политики (Shared по умолчанию)

- 80–90% трафика на nano/cheap/standard
- Soft + hard дневные/месячные бюджеты; месячный cap хаба
- Алерты 70% / 90%; hard-stop на 100%
- Ask/Plan дешёвые; Boost поднимает до strong

## Где настраивать

- `instances/<id>/hub.yaml` — бюджеты, режим по умолчанию
- LiteLLM: `deploy/docker/litellm/`
- Web: Settings → Budget / Usage
