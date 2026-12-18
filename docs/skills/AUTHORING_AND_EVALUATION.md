# Skills: authoring, trust, and evaluation

Skills are **versioned procedures**, not agent personas. They describe workflow and expected outcomes within capabilities the Hub already granted. They never receive credentials and cannot change security policy or expand permissions.

## Selection vs execution

| Score | What it measures | Fixtures |
| --- | --- | --- |
| **selection_score** | Did the catalog pick the right skill(s)? | `evals/<skill>/cases.yaml` |
| **execution_score** | Was the *result* useful under a task rubric? | `evals/<skill>/execution.yaml` |

Always report them separately. A perfect selector with a weak procedure is still a fail for product quality.

```text
uv run python -c "from ai_hub_skills.eval_runner import run_full_eval_suite; import json; print(json.dumps(run_full_eval_suite()['summary'], indent=2))"
```

## First-party quality contract

Each priority skill ships `QUALITY.yaml` beside `manifest.yaml` / `SKILL.md`:

- purpose and non-goals
- required context
- required / optional tools
- risk and trust level
- expected output schema
- acceptance rubric family
- known failure modes
- test fixtures
- version and changelog

Rubric families (task-specific, not exact wording): `code_review`, `incident_response`, `architecture_review`, `presentation`, `document_writing`, `task_breakdown` — see `ai_hub_skills.rubrics`.

## Execution harness

`ai_hub_skills.execution_eval` runs a skill against fixed tasks with:

- controlled model metadata (provider / name / version)
- tool mocks and tool-call allow/deny policy
- token budget and timeout
- structured assertions + reference facts
- optional human scores for subjective dims (design, UX, docs)

Default CI executor is **golden replay** (deterministic). Swap in a live model executor for offline quality campaigns; provenance still records model, skill, tools, dataset, latency, and cost.

Human review is **queued**, not a silent skip: `needs_human_review=true` while auto checks can still pass.

## Regression gate

Changes to skills, selector, model routing, or tool schemas must pass selection + execution evals **or** carry a documented waiver in `packages/skills/evals/WAIVERS.yaml` (`reason`, `owner`, optional `expires_at` / `ticket`).

```python
from ai_hub_skills.regression_gate import run_regression_gate
gate = run_regression_gate(change_kind="skill", skill_id="code-review")
assert gate.ok
```

## Trust / import policy

| Source | Default status | Permissions |
| --- | --- | --- |
| first_party | approved (after review) | declared, advisory only |
| imported / community | **quarantined** | stripped to `prompt` (+ read-only allowlist) |

Imported skills:

1. Static validation (injection, credentials, scripts)
2. **No** automatic executable code
3. **No** permission escalation
4. Provenance + license metadata required
5. Quarantined body is **not** injected as system instructions until reviewed

Policy helper: `ai_hub_skills.trust.skills_cannot_receive_credentials()`.

## Pinning, deprecation, rollback

Per-project pins live in a YAML policy (`ai_hub_skills.pinning.ProjectSkillPolicy`):

- pin skill id → version
- disable list
- deprecation replacement map
- rollback = re-pin previous version with reason

## Lifecycle

Statuses: `draft → validated → reviewed → approved → deprecated/disabled` (+ `quarantined` for imports).

- `POST /api/v1/skills/{id}/lifecycle` (owner/admin): **approve requires reviewed + eval evidence** (`eval_passed` / `execution_eval_passed` or `run_evals:true`).
- First-party packages may ship as `approved` on disk; community/imported stay **quarantined** until review.
- Package body is prompt procedure text only — **never executed as code** even when trusted.

## Dependencies

Manifest `dependencies: ["other-skill", "other@1.2.0"]`. Selection expands deps, rejects **cycles** and **version conflicts**, and surfaces warnings for unsafe/incompatible pins.

## Priority catalog (execution fixtures)

Not a volume race — owner AI-HUB workflows with golden tasks:

1. `code-review` (+ SQL via related cases)
2. `incident-triage-5xx`
3. `architecture-adr`
4. `presentation-narrative`
5. `document-writing`
6. `task-decomposition`
7. `app-security-review`
8. `debugging-rca`
9. `meeting-prep-summary`
10. `requirements-to-plan`
11. `database-migrations`

Admin UI: `/skills` — list versions/status, preview selection reasons, eval dashboard.  
Sample report: `docs/skills/SAMPLE_EVALUATION_REPORT.md`.

## Authoring checklist

1. Write `manifest.yaml` + `SKILL.md` (Process / Forbidden / Bar / QA).
2. Add `QUALITY.yaml`.
3. Add selection `cases.yaml` and execution `execution.yaml`.
4. Run selection + execution suite; keep scores separate.
5. Bump version + changelog; run regression gate before merge.
6. Do not mark `approved` without review/eval policy.
