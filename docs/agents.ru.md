# Агенты и режимы сессии

## Режимы

| Режим | Поведение | Тир по умолчанию |
|---|---|---|
| **Ask** | Ответы; read-only tools | nano / cheap |
| **Plan** | Исследование + план; без apply | cheap → strong для финала |
| **Agent** | Исполнение: правки, MCP, tasks | по агенту |
| **Debug** | Гипотезы → repro → минимальный фикс | cheap + standard |
| **Multitask** | Параллельные задачи | per-task |

## Роутер

```mermaid
flowchart LR
  msg[User_message] --> router[Nano_router]
  router --> agent[Niche_agent]
  agent --> skills[Skills]
  agent --> mcp[MCP_grants]
  agent --> llm[Model_tier]
```

![Agent router](assets/agent-router.svg)

Working Profile подмешивается **до** skills, чтобы предпочтения переживали смену роли.

## Каталог (40+)

Product, Backend, Frontend, Data, Quality, Docs/biz, Ops, AI, Meta — YAML в `packages/agents/agents_catalog/`. Свои роли можно добавлять без правок ядра.
