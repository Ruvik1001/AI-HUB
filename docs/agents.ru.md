# Агенты и skills

## Режимы сессии

| Режим | Поведение | Тир по умолчанию |
|---|---|---|
| **Ask** | Ответы; read-only tools | nano / cheap |
| **Plan** | Исследование + план; без apply | cheap → сильнее для финала |
| **Agent** | Исполнение: правки, Hub tools (`local_*`, docs, …) | по агенту |
| **Debug** | Гипотезы → repro → минимальный фикс | cheap + standard |
| **Multitask** | Durable Task + параллельная работа | per-task |

Полный пайплайн хода (auth → skills → fast/оркестрация): [request-flow.ru.md](request-flow.ru.md).

## Агенты ≠ skills

- **Агент** — персона (кто отвечает): цель, тир модели, system prompt, дефолтные skill id.
- **Skill** — плейбук в system prompt (как работать): DoD, coding craft, презентации, …

```mermaid
flowchart LR
  msg[Сообщение] --> router[Keyword_route_agent]
  router --> agent[Персона_агента]
  agent --> bind[SkillCatalog.bind]
  msg --> suggest[Skill_по_ключевым_словам]
  suggest --> bind
  bind --> llm[LLM_плюс_tools]
  llm --> more[skills_list_или_skills_apply]
```

Working Profile подмешивается **до** skills.

## Где лежат

| Что | Путь |
|-----|------|
| Реестр агентов + keyword-роутер | `packages/agents/src/ai_hub_agents/catalog.py` |
| Опциональные YAML агентов | `packages/agents/agents_catalog/*.yaml` |
| Файлы skills | `packages/skills/skills_catalog/` |
| Лоадер + `SKILL_TRIGGERS` | `packages/skills/src/ai_hub_skills/catalog.py` |

## Как skills цепляются на ход

1. База — `skills` выбранного агента (или `cost_aware`).
2. Добавляются id из `SkillCatalog.suggest(message)` по ключевым словам.
3. В VS Code всегда `codebase_nav`; в Agent/Debug/Multitask ещё `coding_craft`.
4. `bind(...)` склеивает тексты плейбуков в `system_extra`.
5. Модель может догрузить ещё через `skills_list` / `skills_apply`.

## Каталог агентов (40+)

Product, Backend, Frontend, Data, Quality, Docs/biz, Ops, AI, Meta — см. EN [agents.md](agents.md) или `catalog.py`. Свои роли — YAML в `agents_catalog/` без правок ядра.
