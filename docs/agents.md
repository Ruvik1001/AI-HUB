# Agents & session modes

## Session modes

| Mode | Behavior | Default tier |
|---|---|---|
| **Ask** | Answers only; read-only tools | nano / cheap |
| **Plan** | Research + plan/ADR; no apply | cheap → strong for final |
| **Agent** | Execute: edits, MCP, tasks | per agent |
| **Debug** | Hypotheses → repro → minimal fix | cheap + standard |
| **Multitask** | Parallel Task Manager jobs | per-task policy |

## Router

```mermaid
flowchart LR
  msg[User_message] --> router[Nano_router]
  router --> agent[Niche_agent]
  agent --> skills[Skills]
  agent --> mcp[MCP_grants]
  agent --> llm[Model_tier]
```

![Agent router](assets/agent-router.svg)

Working Profile is injected **before** skills so preferences survive role switches.

## Catalog (40+)

Product: `product_intake`, `project_bootstrap`, `architect`, `adr_writer`, `tech_spike`

Backend: `python_backend`, `fastapi_specialist`, `django_specialist`, `go_service`, `dotnet_service`, `typescript_strict`

Frontend: `frontend_react`, `nextjs_specialist`, `flutter_mobile`

Data: `sql_query_tuner`, `db_architect`, `migration_surgeon`, `data_analyst`, `dashboard_builder`

Quality: `hotfix`, `refactor`, `api_contract`, `debugger`, `flaky_test_hunter`, `perf_profiler`, `tester`, `ui_tester_playwright`, `load_tester`, `reviewer`, `security_auditor`, `dependency_auditor`

Docs/biz: `docs_gost`, `tz_writer`, `pmi_writer`, `presenter`, `pitch_deck`, `analyst`

Ops: `devops_compose`, `ansible_fleet`, `ci_github_actions`, `sre_incident`, `log_forensics`, `linux_diag`, `release_manager`, `rollback_captain`

AI: `prompt_engineer`, `agent_engineer`, `skill_author`, `rag_tuner`, `eval_harness`

Meta: `assistant`, `researcher`, `cost_optimizer`

YAML lives in `packages/agents/agents_catalog/`. Clone/export to add custom roles without core changes.
