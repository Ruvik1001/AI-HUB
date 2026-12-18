# Как проходит запрос в чате

Одно сообщение (Web / Telegram / VS Code) идёт в `POST /api/v1/chat` → `apps/api/.../services/chat.py`. Каналы делят одну continuum-беседу.

## Этапы (каждый ход)

```mermaid
flowchart TD
  in[Сообщение_из_канала] --> auth[Auth_бюджет_lock]
  auth --> conv[Continumm_беседа]
  conv --> mode[Режим_сессии]
  mode --> agent[Роутинг_агента]
  agent --> skills[Подмешивание_skills]
  skills --> sys[Сборка_system_prompt]
  sys --> depth[Тир_и_набор_tools]
  depth --> path{Оркестрация?}
  path -->|нет| fast[Один_проход_LLM_плюс_tools]
  path -->|да| plan[Планировщик]
  plan --> workers[Дешёвые_воркеры_фаз]
  workers --> assemble[Сборка]
  fast --> gates[Quality_gates_опционально]
  assemble --> gates
  gates --> out[Ответ_usage_запись_в_БД]
```

| # | Этап | Что происходит | Где в коде |
|---|------|----------------|------------|
| 1 | Гейт | Lock хаба, бюджет, auth | начало `chat.py` |
| 2 | Беседа | Sticky continuum или новый тред | `ConversationService` |
| 3 | Режим | Ask / Plan / Agent / Debug / Multitask | запрос или default беседы |
| 4 | Агент | Явный `agent_id`, иначе keyword `route_agent`, иначе sticky | `packages/agents` |
| 5 | Skills | Pin агента/запроса + keyword/intent `select` (без LLM на каждый короткий вопрос) + progressive bind; в ответе `applied_skills` | `packages/skills` |
| 6 | Контекст | Working Profile, Operator, политика режима, шпаргалка tools, превью файлов | memory + chat |
| 7 | Модель / tools | Auto depth; allowlist tools по режиму/каналу/ops | `estimate_auto_depth`, фильтры |
| 8a | Fast path | Один LLM-цикл с tools | `should_orchestrate` = false |
| 8b | Оркестрация | Planner → воркеры фаз → assemble | `phase_plan.py` |
| 9 | Gates | Delivery/QA через Artifact Factory (счётчики вызовов — interim; структурный QA в doc_create) | `artifact_factory.gates` |
| 10 | Persist | Ответ ассистента, usage, иногда Task (Multitask) | БД |

**Multitask** ещё создаёт durable Task; первый ответ всё равно идёт через этот chat-путь.

## Агенты ≠ skills

| | **Агенты** | **Skills** |
|---|------------|------------|
| Роль | Персона (тир, цель, system prompt) | Версионируемые процедуры (`manifest.yaml` + `SKILL.md`) |
| Где | `packages/agents/.../catalog.py` + `agents_catalog/*.yaml` | `skills_catalog/first_party/<id>/` (+ team/user/imported) |
| Выбор | UI, sticky или keyword-роутер | Keywords → intents → pins/presets → mode/risk/budget; tools `skills_list` / `skills_apply` |
| Эффект | «Кем» отвечаем | «Как» работать — **не** расширяет authz |

Примеры первой волны: `coding-implementation`, `codebase-navigation`, `incident-triage-5xx`, … Статусы: `GET /api/v1/skills`. Evals: `GET /api/v1/skills/evals/dashboard`.

## Fast path vs оркестрация

- **Fast path** — короткие вопросы, дешёвые тиры, простой tool-use.
- **Оркестрация** — доки/презы, несколько URL, обход репы, «по шагам», «качественно» → JSON-план → воркеры → сборка ответа/файла.

Operator Mode не отдельный пайплайн: усиливает tool-политику и может добавить structured SSH.

## MCP (SDK v2 в чате при grant)

- Официальный **MCP Python SDK** `mcp>=2.3,<3` (`packages/mcp_manager`).
- Транспорты: `memory` (фикстуры/тесты), `stdio` (allowlist + `enabled_runtime`), Streamable HTTP, legacy SSE.
- После **discover** + **grant** инструменты попадают в тот же `tools` массив ModelRouter (`mcp.<server>.<tool>`).
- Сервер заново проверяет grants на каждый вызов; deny важнее allow; в Ask — только read-risk MCP.
- Ручной `POST /api/v1/mcp/invoke` остаётся для admin/debug.
- ПК по-прежнему через VS Code `local_*`.

## Куда смотреть в репо

```
apps/api/src/ai_hub_api/routers/chat.py     # HTTP
apps/api/src/ai_hub_api/services/chat.py   # весь ход
packages/agents/                           # персоны, tools, phase_plan
packages/skills/skills_catalog/            # плейбуки
packages/llm/                              # роутер моделей / тиры
packages/memory/                           # Working Profile
```

См. также: [agents.ru.md](agents.ru.md), [architecture.ru.md](architecture.ru.md). EN: [request-flow.md](request-flow.md).
