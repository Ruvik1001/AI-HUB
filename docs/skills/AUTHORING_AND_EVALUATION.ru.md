# Skills: авторинг, доверие и оценка

Skills — это **версионируемые процедуры**, а не персоны агентов. Они описывают workflow и ожидаемые результаты в рамках возможностей, которые Hub уже выдал. Они никогда не получают credentials и не могут менять политику безопасности или расширять permissions.

## Selection vs execution

| Score | Что измеряет | Фикстуры |
| --- | --- | --- |
| **selection_score** | Каталог выбрал правильный skill(ы)? | `evals/<skill>/cases.yaml` |
| **execution_score** | Был ли *результат* полезен по task rubric? | `evals/<skill>/execution.yaml` |

Всегда сообщайте их отдельно. Идеальный селектор со слабой процедурой — всё равно провал по качеству продукта.

```text
uv run python -c "from ai_hub_skills.eval_runner import run_full_eval_suite; import json; print(json.dumps(run_full_eval_suite()['summary'], indent=2))"
```

## Контракт качества first-party

Каждый приоритетный skill поставляется с `QUALITY.yaml` рядом с `manifest.yaml` / `SKILL.md`:

- purpose и non-goals
- required context
- required / optional tools
- risk и trust level
- expected output schema
- acceptance rubric family
- known failure modes
- test fixtures
- version и changelog

Семейства rubric (по задаче, не дословно): `code_review`, `incident_response`, `architecture_review`, `presentation`, `document_writing`, `task_breakdown` — см. `ai_hub_skills.rubrics`.

## Execution harness

`ai_hub_skills.execution_eval` запускает skill на фиксированных задачах с:

- контролируемыми метаданными модели (provider / name / version)
- tool mocks и политикой allow/deny tool-call
- token budget и timeout
- structured assertions + reference facts
- опциональными human scores для субъективных измерений (design, UX, docs)

Исполнитель CI по умолчанию — **golden replay** (детерминированный). Для офлайн-кампаний качества можно подставить live model executor; provenance всё равно фиксирует model, skill, tools, dataset, latency и cost.

Human review **в очереди**, а не тихий skip: `needs_human_review=true`, пока авто-проверки могут проходить.

## Regression gate

Изменения в skills, selector, model routing или tool schemas должны пройти selection + execution evals **или** иметь документированный waiver в `packages/skills/evals/WAIVERS.yaml` (`reason`, `owner`, опционально `expires_at` / `ticket`).

```python
from ai_hub_skills.regression_gate import run_regression_gate
gate = run_regression_gate(change_kind="skill", skill_id="code-review")
assert gate.ok
```

## Trust / политика импорта

| Источник | Статус по умолчанию | Permissions |
| --- | --- | --- |
| first_party | approved (после ревью) | declared, только advisory |
| imported / community | **quarantined** | сведены к `prompt` (+ read-only allowlist) |

Импортированные skills:

1. Статическая валидация (injection, credentials, scripts)
2. **Нет** автоматического исполняемого кода
3. **Нет** эскалации прав
4. Обязательны provenance + license metadata
5. Тело в карантине **не** инжектится как system instructions до ревью

Policy helper: `ai_hub_skills.trust.skills_cannot_receive_credentials()`.

## Pinning, deprecation, rollback

Per-project pins живут в YAML-политике (`ai_hub_skills.pinning.ProjectSkillPolicy`):

- pin skill id → version
- disable list
- deprecation replacement map
- rollback = re-pin предыдущей версии с reason

## Приоритетный каталог (execution fixtures)

Не гонка объёма — владельческие workflow AI-HUB с golden tasks:

1. `code-review`
2. `incident-triage-5xx`
3. `architecture-adr`
4. `presentation-narrative`
5. `document-writing`
6. `task-decomposition`

Пример отчёта: `docs/skills/SAMPLE_EVALUATION_REPORT.ru.md`.

## Чеклист авторинга

1. Написать `manifest.yaml` + `SKILL.md` (Process / Forbidden / Bar / QA).
2. Добавить `QUALITY.yaml`.
3. Добавить selection `cases.yaml` и execution `execution.yaml`.
4. Прогнать selection + execution suite; держать scores раздельно.
5. Поднять version + changelog; перед merge прогнать regression gate.