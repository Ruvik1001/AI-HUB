# Целевая архитектура (модульный монолит)

**Дата аудита:** 2026-12-18  
**Ограничение:** оставаться модульным монолитом; без microservices / Kafka / K8s / Temporal, пока измеренное требование не заставит. Предпочитать интерфейсы внутри пакетов.

---

## 1. Доменные плоскости

| Плоскость | Ответственность | Текущее зерно | Целевые контракты |
|-------|----------------|--------------|------------------|
| **Conversation & Orchestration** | Session, mode, continuum, plan/fast path, cancel, assemble | `services/chat.py`, `phase_plan.py` | Стабильный `Run` API; извлечь orchestration из HTTP |
| **Model Gateway** | Tiers, providers, tool calling, budget, telemetry | `packages/llm` | Провайдер-нейтральные адаптеры; capability matrix; опциональный LiteLLM *адаптер* только если оправдан |
| **Tool Execution Plane** | Unified registry: native + MCP + local bridge + connectors | `ssh_tool.execute_tool_call`, `mcp_manager`, `local_jobs` | Namespaced tool IDs, JSON Schema I/O, risk class, approval, audit, server re-authz |
| **Skills Platform** | Курируемые playbooks, metadata, trust, eval | `packages/skills` | Manifest обязателен; keyword filter + опциональный ranking; без remote exec |
| **Artifact Factory** | Typed content → render adapters → preview QA → store | `packages/artifact_factory` (+ тонкий `doc_create`) | LO thumbnail/PDF worker; убрать legacy OOXML |
| **IDE Experience** | VS Code host, webview app, bridge, diffs | `vscode-extension`, `local-bridge` | Тонкий host; asset bundle; Markdown; local tools с scope capability |
| **Project & Task Workflows** | Durable FSM, handlers, artifacts | `packages/tasks`, `projects` | Расширить handlers; честный status; тяжёлые jobs у worker |
| **Integration & Event Plane** | OAuth, webhooks, sync (будущее) | тонкий / отсутствует | Idempotent events; не только MCP |
| **Operations & Incidents** | Lockdown, abort, health, runbooks | `hub_control`, health | Сильнее health probes; audit read |
| **Governance** | Tenancy, RBAC, secrets, retention, quotas | `core`, privacy, budgets | RLS fail-closed; реальные quotas позже |

---

## 2. Unified tool contract (иллюстративно)

Каждый tool (native / MCP / bridge) должен нормализоваться к:

- `id` (namespaced), `description`, `input_schema`, `output_schema`
- `risk`: `read` | `write_reversible` | `execute` | `external_send` | `production_change`
- `permissions`, `requires_approval`, `execution_location`, `timeout_seconds`, `idempotent`
- Сервер **повторно проверяет** grants при каждом invoke (никогда не доверять только списку tools от LLM)

MCP становится **протокольным адаптером**, питающим этот registry — не параллельным путём chat и не единственным типом connector.

---

## 3. Целевое MCP (после baseline)

1. Зафиксировать официальный MCP Python SDK (прочитать v2 migration notes до апгрейда).
2. Жизненный цикл сессии: initialize → tools/list (pagination) → tools/call; reconnect/backoff/timeout.
3. Транспорты: STDIO + Streamable HTTP; SSE только если требуется.
4. Маппить обнаруженные tools в Tool Execution Plane с grants hub/user/role/project.
5. Инжектить **разрешённые** MCP tools в `tools` ModelRouter на этот ход.
6. Держать FS рабочей области пользователя через VS Code bridge (`local_*`), а не MCP filesystem контейнера API против дисков пользователя.

---

## 4. Целевой artifact pipeline

Brief → research → typed structure → design system → render adapter → preview (PDF/images в sandbox) → QA defects → revision → deliver PPTX/DOCX + опционально PDF/notes.

**Гейты по числу вызовов** deck/doc остаются временной safety net, а не планкой качества.

---

## 5. Целевая tenancy

- Приложение фильтрует по `hub_id` **и** RLS fail-closed при незаданном `app.hub_id`.
- Worker-сессии всегда выставляют GUC.
- В доках терминология `hub_id` (убрать вводящий `tenant_id`, пока не появится реальная колонка).

---

## 6. Non-goals (ближний срок)

- Переписывание в microservices
- Замена ARQ на Temporal «потому что enterprise»
- Поставка сотен непроревьюенных сторонних skills
- Заявления LiteLLM/pgvector, пока нет пакетов/миграций