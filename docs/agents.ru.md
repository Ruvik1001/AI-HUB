# Агенты и skills

## Режимы сессии

| Режим | Поведение | Тир по умолчанию |
|---|---|---|
| **Ask** | Ответы; read-only tools | nano / cheap |
| **Plan** | Исследование + план; без apply | cheap → сильнее для финала |
| **Agent** | Исполнение: правки, Hub tools (`local_*`, docs, …) | по агенту |
| **Debug** | Гипотезы → repro → минимальный фикс | cheap + standard |
| **Multitask** | Durable Task + параллельная работа | per-task |

Полный пайплайн хода: [request-flow.ru.md](request-flow.ru.md).

## Агенты ≠ skills

| | **Агент** | **Skill** |
|---|-----------|-----------|
| Роль | Персона / зона ответственности (кто отвечает) | Процедура задачи (как работать) |
| Содержимое | Цель, тир, system prompt, дефолтные skill id | `manifest.yaml` + `SKILL.md` |
| Выбор | UI, sticky, keyword-роутер | Keywords → intents → pins/presets → фильтры |
| Права | Сам по себе tools не выдаёт | **Не может** расширять permissions, включать tools или обходить approvals |

Working Profile подмешивается **до** skills.

## Платформа skills

| Что | Путь |
|-----|------|
| Manifest (Pydantic) | `packages/skills/src/ai_hub_skills/manifest.py` |
| Лоадер, aliases, presets | `catalog.py` |
| Selection (без LLM на каждый короткий вопрос) | `selection.py` |
| Trust / injection | `trust.py` |
| Progressive disclosure | `progressive.py` |
| Eval runner + fixtures | `eval_runner.py`, `packages/skills/evals/` |
| First-party каталог | `skills_catalog/first_party/<id>/` |
| HTTP | `GET /api/v1/skills`, `POST /api/v1/skills/select`, `GET /api/v1/skills/evals/dashboard` |

Статусы: `draft` → `reviewed` → `approved` (`disabled` / `deprecated`). Импортированные skills — недоверенные до review; shell из текста skill не исполняется автоматически.

### Подмешивание на ход

1. Pin дефолтов агента + `skill_ids` / `skill_preset`.
2. Auto: keywords + дешёвые intent-правила (без LLM на короткий вопрос).
3. Фильтры: mode, disabled, risk/tools, token budget.
4. Progressive bind только нужных секций.
5. В ответе: `applied_skills` (id + reasons), `skill_intents`.
6. `skills_list` / `skills_apply` mid-turn без эскалации authz.

Legacy id (`codebase_nav`, `coding_craft`, …) резолвятся в first-party пакеты.

## Первая волна (curated)

Engineering, Product/UI/Data, Documents, SRE/support, Team + built-ins (`cost_aware`, `security_basics`, `dod_checklist`) — полный список и статусы: `GET /api/v1/skills`. EN: [agents.md](agents.md).

## Каталог агентов (40+)

См. EN [agents.md](agents.md) или `packages/agents/.../catalog.py`. Новые роли — YAML в `agents_catalog/`; новые skills — каталог `first_party/` / `team` / `user` без правок ядра.
