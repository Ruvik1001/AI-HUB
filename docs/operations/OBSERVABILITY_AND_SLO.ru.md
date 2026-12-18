# Observability и SLO

AI-HUB поставляет tracing, совместимый с OpenTelemetry, и метрики с низкой кардинальностью без обязательного OTel SDK в runtime. Опциональные пакеты `opentelemetry` пробрасывают spans при установке.

## Распространение

Безопасные поля проходят API → baggage ARQ → worker → result:

| Поле | Источник | Примечания |
| --- | --- | --- |
| `trace_id` | `X-Trace-Id` / W3C `traceparent` | Генерируется, если отсутствует |
| `correlation_id` | `X-Correlation-Id` | Короткий id для поддержки |
| `job_id` | UUID задачи | Не метка метрики |
| `tenant_id` | hub_id | Не секрет; не метка метрики |
| `project_id` | когда известен | Только structured logs/events |
| `actor_type` | user\|worker\|system\|integration | |
| `provider` / `tool_name` | когда известны | В метриках — `provider` / `tool_class` |
| `deployment_version` | `AIHUB_DEPLOYMENT_VERSION` / `GIT_SHA` | В каждом ответе, способном вернуть 5xx |

**Никогда** в telemetry по умолчанию: тела промптов, исходный код, учётные данные, сырой вывод инструментов, полные строки токенов.

## Кардинальность

Метки метрик — allowlist (`service`, `route_class`, `method`, `status_class`, `handler`, `provider`, `tool_class`, `outcome`, `error_class`). tenant/user/job/project/trace id **запрещены** как метки. Разбивка затрат по tenant — в structured cost events (`ai_hub_core.observability.cost`).

## Health

| Endpoint | Значение |
| --- | --- |
| `GET /livez` | Процесс жив — **без** проверок зависимостей |
| `GET /startup` (`/startupz`) | Startup — **нужна БД**; Redis информационно (K8s startupProbe) |
| `GET /readyz` | Нужна БД; отчёт Redis + heartbeat воркера |
| `GET /health` | Агрегированный статус + `deployment_version` |
| `GET /metrics` | Текст Prometheus |
| Worker | Redis `aihub:worker:heartbeat` (liveness), `aihub:worker:ready` (приём) |

Liveness **не** должен дёргаться при временной деградации LLM/MCP.

## Метрики (RED / USE-ish)

- RED: `aihub_http_requests_total`, `aihub_http_latency_ms_avg`, исходы задач
- Очередь: age/depth, `aihub_worker_leases`, retries
- Инструменты: `aihub_tool_calls_total`, таймауты, `aihub_mcp_health`, rate limits
- Артефакты / интеграции / DB pool: см. EN doc
- Логи: `structured_log` — JSON с trace/correlation/job/incident; redaction
- Cost/tokens: в метриках только по **provider**; детальные rollup — через cost events

## SLI / SLO (от базовых линий — не маркетинг)

Базовые линии из текущего CI + unit/integration (2026-12-18). Цели — **начальные**; пересматривать после окон измерений в production.

| Область | SLI | Базовая линия (сейчас) | Начальная цель SLO | Заметка по error budget |
| --- | --- | --- | --- | --- |
| Доступность API | Доля non-5xx на `/api/*` | Local/CI: нет устойчивых 5xx при mock LLM; prod не измерялось | **99.0%** в месяц (не 99.99%) | Повышать только после 30d prod |
| Задержка API | p95 route_class=chat | Prod не измерялось; CI unit | **Собрать 14d**, затем задать (без выдуманных ms) | Исключения: health probes, admin scrapes |
| Завершение задач | Jobs до `completed` или terminal в срок | Тесты claim/lease + fault зелёные | **95%** queued завершаются или terminal за 30m | Dead-letter — успех оператора для poison |
| Свежесть очереди | Age старейшей queued/retry | Gauge с reconciliation | **≤ 900s** при здоровых workers | Исключать maintenance drains |
| Выполнение MCP | Успешный invoke при grant+ready | Soft-fail с correlation; circuit breaker | **90%** при `ready` сервера | Исключать `circuit_open` / denied grants |
| Генерация артефактов | Успех рендера (schema+QA path) | Visual QA pipeline поставлен; LO опционально | **90%** при здоровом renderer | Stub/недоступный renderer → деградация, не тихий OK |
| Доставка коннекторов | Идемпотентный accept webhook→task | Dedupe + метрика | **99%** accepted / deduped / ignored | Signature fail жжёт budget; duplicate ≠ failure |

### Как измерять

1. Скрейпить `/metrics` + логировать `trace_id` на 5xx.
2. Еженедельный обзор: burn rate относительно таблицы выше.
3. Обновлять этот документ измеренными p95 / availability — не выдумывать 99.99%.
4. Operator snapshot: `GET /api/v1/observability/snapshot` → `slo` (`ai_hub_core.observability.slo`). Пока мало samples — `insufficient_data`; зелёный статус не выдумывается.

## Алерты и дашборды

- Правила: `ops/observability/alerts.yaml` (у каждого есть `runbook`)
- Дашборд: `ops/observability/dashboard.json`
- Дедуп / маршрутизация severity / maintenance: `ai_hub_core.observability.alerts.AlertManager`

## Ошибки

- **Для пользователя:** code + короткое сообщение + `correlation_id` / `trace_id`
- **Для оператора:** тип исключения + очищенный detail + `deployment_version` через `sanitize_error`

## Инциденты / postmortem

Публичный payload инцидента включает timeline, ссылки на доказательства, связанные деплои, затронутые проекты, предлагаемое действие, итоговое resolution.  
Шаблон: `docs/operations/postmortems/TEMPLATE.ru.md` (без обвинений).

## Operator API

- `GET /api/v1/observability/snapshot?trace_id=`
- `GET /api/v1/tasks/ops/reconciliation`