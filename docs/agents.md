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

## Agents vs skills

- **Agent** = niche persona (who answers): goal, default model tier, optional system prompt, default skill ids.
- **Skill** = playbook text injected into the system prompt (how to work): DoD, coding craft, presentations, …

```mermaid
flowchart LR
  msg[User_message] --> router[Keyword_route_agent]
  router --> agent[Agent_persona]
  agent --> bind[SkillCatalog.bind]
  msg --> suggest[Skill_keyword_suggest]
  suggest --> bind
  bind --> llm[LLM_plus_tools]
  llm --> more[skills_list_or_skills_apply]
```

Working Profile is injected **before** skills so preferences survive role switches.

## Where they live

| Kind | Path |
|------|------|
| Agent registry (built-in + keyword router) | `packages/agents/src/ai_hub_agents/catalog.py` |
| Optional agent YAML overlays | `packages/agents/agents_catalog/*.yaml` |
| Skill Markdown / YAML | `packages/skills/skills_catalog/` |
| Skill loader + `SKILL_TRIGGERS` | `packages/skills/src/ai_hub_skills/catalog.py` |
| Tools implementing `skills_list` / `skills_apply` | agent tool executor (`ssh_tool.py` / chat tool hub) |

## How skills attach on a turn

1. Start from the agent’s `skills` list (or `cost_aware` if no agent).
2. Append ids from `SkillCatalog.suggest(message)` (keyword hits, capped).
3. On VS Code: always add `codebase_nav`; in Agent/Debug/Multitask also `coding_craft`.
4. `bind(...)` concatenates playbook bodies into `system_extra`.
5. Mid-turn the model may call `skills_list` / `skills_apply` to load more playbooks.

## Agent catalog (40+)

Product: `product_intake`, `project_bootstrap`, `architect`, `adr_writer`, `tech_spike`

Backend: `python_backend`, `fastapi_specialist`, `django_specialist`, `go_service`, `dotnet_service`, `typescript_strict`

Frontend: `frontend_react`, `nextjs_specialist`, `flutter_mobile`

Data: `sql_query_tuner`, `db_architect`, `migration_surgeon`, `data_analyst`, `dashboard_builder`

Quality: `hotfix`, `refactor`, `api_contract`, `debugger`, `flaky_test_hunter`, `perf_profiler`, `tester`, `ui_tester_playwright`, `load_tester`, `reviewer`, `security_auditor`, `dependency_auditor`

Docs/biz: `docs_gost`, `tz_writer`, `pmi_writer`, `presenter`, `pitch_deck`, `analyst`

Ops: `devops_compose`, `ansible_fleet`, `ci_github_actions`, `sre_incident`, `log_forensics`, `linux_diag`, `release_manager`, `rollback_captain`

AI: `prompt_engineer`, `agent_engineer`, `skill_author`, `rag_tuner`, `eval_harness`

Meta: `assistant`, `researcher`, `cost_optimizer`

Clone/export YAML under `agents_catalog/` to add roles without core changes.
