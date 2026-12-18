# Модель ёмкости и нагрузочные сценарии

Сначала базовые линии — **не** выдумывать RPS или 99.9%. Числа — в [PERFORMANCE_BASELINE.md](../engineering/PERFORMANCE_BASELINE.md).

## Профиль малой команды (старт)

| Актор | Параллельность | Заметки |
| --- | --- | --- |
| Login / session | 1–5 | Auth + CSRF |
| Chat (sync, mock LLM) | 2–5 | Живой провайдер — ниже concurrency до измерения p95 |
| Chat streaming | 1–3 | SSE отдельно |
| Task enqueue | 1–5 | ARQ + leases |
| Worker throughput | 1 worker × N jobs | Сначала воркеры, потом шардинг Redis |
| MCP invokes | 1–2 | Нужны grant + ready |
| Artifact render | 1 | CPU/LibreOffice |
| Integration webhooks | краткий burst 10/s | Идемпотентный fingerprint |

## Харнесы в репозитории

| Инструмент | Путь | Статус |
| --- | --- | --- |
| k6 | `scripts/load/k6_smoke.js` | Скрипт готов; прогон **NOT RUN** |
| Locust | `scripts/load/locustfile.py` | Скрипт готов; прогон **NOT RUN** |
| hey | `scripts/load/hey_scenarios.sh` | Скрипт готов; прогон **NOT RUN** |
| Task sketch | `scripts/load_test_tasks.py` | Только inline/dev |

## Узкие места до новых сервисов

1. Исчерпание DB pool
2. Рост age очереди
3. Насыщение worker leases
4. Rate limit провайдера / MCP circuit
5. CPU рендерера артефактов

Сначала вертикально, затем горизонтальные workers. Разделение API — только по метрикам.

## Chaos

`scripts/chaos/CHAOS_CATALOG.md`. Непрогнанное = **NOT RUN**.
