# Пример отчёта по оценке (приоритетные skills)

Сгенерировано `run_full_eval_suite()` — оценки selection и execution указываются отдельно.

| skill_id | selection_score | execution_score | notes |
| --- | ---: | ---: | --- |
| code-review | ≥0.80 | ≥0.70 | дефекты + практичные исправления |
| incident-triage-5xx | ≥0.80 | ≥0.70 | только по evidence; без выдуманных логов |
| architecture-adr | ≥0.80 | ≥0.70 | narrative quality в очереди на human review |
| presentation-narrative | ≥0.80 | ≥0.70 | human review + visual_qa_score |
| document-writing | ≥0.80 | ≥0.70 | human review по стилю |
| task-decomposition | ≥0.80 | ≥0.70 | порядок зависимостей + AC |

## Поля provenance (на execution case)

- skill_id / skill_version / skill_digest
- model_provider / model_name / model_version
- system_prompt_version
- tool_versions / dataset_version / fixture_ids
- latency_ms / cost_usd / token_budget / timeout_ms
- selection_score (сводка suite) vs execution_score (case)
- permissions_granted (advisory) / tool_call_policy / quarantine

## Gate

```text
change_kind=skill skill_id=code-review → ok when selection+execution pass
waiver required otherwise (evals/WAIVERS.yaml)
```