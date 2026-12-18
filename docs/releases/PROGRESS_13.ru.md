# PROGRESS — Prompt 13 (Observability, SLO, ёмкость, chaos)

| Поле | Значение |
|------|----------|
| Дата (UTC) | 2026-12-18 |
| Промпт | user PROMPT 13 |
| Статус | **DONE_WITH_LIMITATIONS** |
| Prod scrape / k6 / Locust / hey | **NOT RUN** |
| Chaos catalog | **NOT RUN** (все C-01…C-10) |
| Push | не выполнялся (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; промпты 00–13 не закоммичены) |

## Объём

Диагностируемая эксплуатация: traces, JSON-логи + redaction, Prometheus, probes, дашборды/алерты/runbooks, реалистичные SLO (без выдуманных 99.9%), load-харнесы, chaos с честным NOT RUN, baseline-отчёт.

## Результат

| Пункт | Итог |
|-------|------|
| G-16 | **Partial** — wiring + harnesses; prod + chaos открыты |
| Экспорт метрик | latency/tool/mcp/integration/db_pool/leases |
| Wiring cost/tool/artifact | UsageLedger / MCP / ArtifactFactory / webhook |
| Startup probe | `/startup`, `/startupz` |
| Chaos / load live | **NOT RUN** |

## Тесты

| Команда | Результат |
|---------|-----------|
| `pytest tests/test_observability.py -q` | **12 passed** |
| k6 / Locust / hey | **NOT RUN** |
| Chaos C-01…C-10 | **NOT RUN** |

## Ограничения

- Нет prod scrape → часто `insufficient_data`
- Load/chaos на этом хосте не гонялись → **NOT RUN** ≠ PASS
- Метрики in-process; истинные p99 — после Prom histograms

Подробности EN: [PROGRESS_13.md](PROGRESS_13.md).
