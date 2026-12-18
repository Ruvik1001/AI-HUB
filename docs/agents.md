# Agents & skills

## Session modes

| Mode | Behavior | Default tier |
|---|---|---|
| **Ask** | Answers; read-only tools | nano / cheap |
| **Plan** | Research + plan; no apply | cheap → stronger for final |
| **Agent** | Execute: edits, Hub tools (`local_*`, docs, …) | per agent |
| **Debug** | Hypotheses → repro → minimal fix | cheap + standard |
| **Multitask** | Durable Task + parallel-friendly work | per-task policy |

Full turn pipeline (auth → skills → fast/orchestrated LLM): [request-flow.md](request-flow.md).

## Agents vs skills (do not confuse)

| | **Agent** | **Skill** |
|---|-----------|-----------|
| Role | Persona / niche responsibility (who answers) | Procedure for a task (how to work) |
| Contains | Goal, model tier, optional system prompt, default skill ids | `manifest.yaml` + `SKILL.md` (triggers, intents, risk, tools) |
| Selection | UI, sticky, keyword `route_agent` | Keywords → intents → pins/presets → policy filters |
| Authority | Does not grant tools by itself | **Cannot** expand permissions, enable tools, or bypass approvals |

```mermaid
flowchart LR
  msg[User_message] --> router[Keyword_route_agent]
  router --> agent[Agent_persona]
  agent --> pin[Pinned_agent_and_request_skills]
  msg --> sel[Skill_select_keywords_plus_intents]
  pin --> sel
  sel --> bind[Progressive_bind]
  bind --> llm[LLM_plus_tools]
  llm --> more[skills_list_or_skills_apply]
```

Working Profile is injected **before** skills so preferences survive role switches.

## Skills platform

| Piece | Path |
|-------|------|
| Typed manifest (`SkillManifest`) | `packages/skills/src/ai_hub_skills/manifest.py` |
| Loader + aliases + presets | `packages/skills/src/ai_hub_skills/catalog.py` |
| Selection (keywords + intents, no per-turn LLM) | `packages/skills/src/ai_hub_skills/selection.py` |
| Trust / injection review | `packages/skills/src/ai_hub_skills/trust.py` |
| Progressive disclosure | `packages/skills/src/ai_hub_skills/progressive.py` |
| Eval runner + fixtures | `packages/skills/src/ai_hub_skills/eval_runner.py`, `packages/skills/evals/` |
| First-party curated packages | `packages/skills/skills_catalog/first_party/<id>/` |
| Team / user / imported overlays | `skills_catalog/{team,user,imported}/` |
| Presets | `skills_catalog/presets.yaml` |
| HTTP | `GET /api/v1/skills`, `POST /api/v1/skills/select`, `GET /api/v1/skills/evals/dashboard` |

Each published skill is a directory:

```
first_party/incident-triage-5xx/
  manifest.yaml   # id, version, triggers, intents, risk, tools, status, trust…
  SKILL.md        # procedure body (sections for progressive inject)
```

Lifecycle statuses: `draft` → `reviewed` → `approved` (or `disabled` / `deprecated`). Imported skills are untrusted until reviewed; embedded shell is never auto-executed.

### How skills attach on a turn

1. Pin agent default skill ids + request `skill_ids` / `skill_preset`.
2. Auto-select via keywords + cheap intent heuristics (rules/cache — **no** LLM call per short question).
3. Filter by mode, disabled ids, risk/tool availability, token budget.
4. Progressive `bind` injects only needed sections.
5. Response includes `applied_skills` (id + reasons) and `skill_intents`.
6. Mid-turn: `skills_list` / `skills_apply` (still cannot escalate authz).

Chat request fields: `skill_ids`, `disabled_skills`, `disable_auto_skills`, `skill_preset`.

Legacy flat ids (`codebase_nav`, `coding_craft`, …) alias to first-party packages.

## First-wave catalog (curated)

**Engineering:** codebase-navigation, architecture-adr, requirements-to-plan, tdd-test-strategy, coding-implementation, safe-refactoring, code-review, debugging-rca, performance-profiling, api-design, database-migrations, app-security-review, dependency-supply-chain, cicd-docker-release

**Product/UI/Data:** prd-user-stories, ux-accessibility, frontend-engineering, vscode-extension-engineering, data-analysis-charts

**Documents:** technical-writing, research-with-citations, presentation-narrative, visual-slide-qa, proposal-pitch, document-writing, revision-loop

**SRE/support:** incident-triage-5xx, observability-analysis, slo-postmortem, safe-remediation, customer-support-escalation

**Team:** meeting-prep-summary, task-decomposition

**Built-ins:** cost_aware, security_basics, dod_checklist

Statuses and versions: `GET /api/v1/skills`. Eval dashboard: `GET /api/v1/skills/evals/dashboard`.

## Agents catalog (40+)

Product: `product_intake`, `project_bootstrap`, `architect`, `adr_writer`, `tech_spike`

Backend: `python_backend`, `fastapi_specialist`, `django_specialist`, `go_service`, `dotnet_service`, `typescript_strict`

Frontend: `frontend_react`, `nextjs_specialist`, `flutter_mobile`

Data: `sql_query_tuner`, `db_architect`, `migration_surgeon`, `data_analyst`, `dashboard_builder`

Quality: `hotfix`, `refactor`, `api_contract`, `debugger`, `flaky_test_hunter`, `perf_profiler`, `tester`, `ui_tester_playwright`, `load_tester`, `reviewer`, `security_auditor`, `dependency_auditor`

Docs/biz: `docs_gost`, `tz_writer`, `pmi_writer`, `presenter`, `pitch_deck`, `analyst`

Ops: `devops_compose`, `ansible_fleet`, `ci_github_actions`, `sre_incident`, `log_forensics`, `linux_diag`, `release_manager`, `rollback_captain`

AI: `prompt_engineer`, `agent_engineer`, `skill_author`, `rag_tuner`, `eval_harness`

Meta: `assistant`, `researcher`, `cost_optimizer`

Clone/export YAML under `agents_catalog/` to add roles without core changes. Add skills under `skills_catalog/first_party/` (or team/user) without core changes.
