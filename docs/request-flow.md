# How a chat request runs

One user message (Web / Telegram / VS Code) hits `POST /api/v1/chat` → `apps/api/.../services/chat.py`. Channels share the same continuum conversation.

## Stages (every turn)

```mermaid
flowchart TD
  in[Channel_message] --> auth[Auth_budget_lock]
  auth --> conv[Continumm_conversation]
  conv --> mode[Session_mode]
  mode --> agent[Agent_route]
  agent --> skills[Skills_bind]
  skills --> sys[System_prompt_assemble]
  sys --> depth[Depth_tier_and_tools]
  depth --> path{Orchestrate?}
  path -->|no| fast[Single_LLM_pass_plus_tools]
  path -->|yes| plan[Planner]
  plan --> workers[Cheap_phase_workers]
  workers --> assemble[Assemble]
  fast --> gates[Quality_gates_optional]
  assemble --> gates
  gates --> out[Reply_usage_persist]
```

| # | Stage | What happens | Code / path |
|---|--------|--------------|-------------|
| 1 | Gate | Hub lock, budget, auth | `chat.py` start |
| 2 | Conversation | Sticky continuum or new thread | `ConversationService` |
| 3 | Mode | Ask / Plan / Agent / Debug / Multitask | request or conv default |
| 4 | Agent | Explicit `agent_id`, else keyword `route_agent`, else sticky | `packages/agents` |
| 5 | Skills | Agent/request pins + keyword/intent `select` (no per-turn LLM) + progressive bind; response exposes `applied_skills` | `packages/skills` |
| 6 | Context | Working Profile, operator block, mode policy, tool cheat-sheet, file previews | memory + chat |
| 7 | Model / tools | Auto depth tier; tool allowlist by mode/channel/ops | `estimate_auto_depth`, tool filters |
| 8a | Fast path | One LLM loop with tools (`max_tool_rounds`) | `should_orchestrate` = false |
| 8b | Orchestrated | Planner → phase workers → assemble | `phase_plan.py` |
| 9 | Gates | Delivery/QA gates via Artifact Factory (call counts interim; structural QA on doc_create) | `artifact_factory.gates` |
| 10 | Persist | Assistant message, usage ledger, optional Task (Multitask) | DB |

**Multitask** also creates a durable Task and may enqueue worker handling; the first reply still goes through this chat path.

## Agents vs skills (do not confuse)

| | **Agents** | **Skills** |
|---|------------|------------|
| Role | Niche persona (tier bias, goal, system prompt) | Versioned procedures (`manifest.yaml` + `SKILL.md`) |
| Where | `packages/agents/.../catalog.py` + `agents_catalog/*.yaml` | `skills_catalog/first_party/<id>/` (+ team/user/imported) |
| Selection | UI, sticky, or keyword router | Keywords → intents → pins/presets → mode/risk/budget; tools `skills_list` / `skills_apply` |
| Effect | Who you “are” this turn | How to work — **cannot** expand authz |

First-wave examples: `coding-implementation`, `codebase-navigation`, `incident-triage-5xx`, `presentation-narrative`, … Statuses: `GET /api/v1/skills`. Evals: `GET /api/v1/skills/evals/dashboard`.

## Fast path vs orchestration

- **Fast path** — short Q&A, cheap tiers, simple tool use (weather, one URL, small ask).
- **Orchestration** — docs/decks, multi-URL, repo explore, long “по шагам”, quality keywords → planner JSON → workers with limited tools → assemble answer/file.

Operator Mode (owner/ops) forces Agent-like tool policy and can add structured SSH tools; it does not invent a separate pipeline.

## MCP (SDK v2 in chat when granted)

- Official **MCP Python SDK** `mcp>=2.3,<3` (see `packages/mcp_manager`).
- Transports: `memory` (fixtures/tests), `stdio` (allowlisted executables + `enabled_runtime`), Streamable HTTP, legacy SSE.
- After **discover** + **grant**, tools appear in the same ModelRouter `tools` array as native Hub tools (`mcp.<server>.<tool>`).
- Server re-checks grants on every invoke; deny overrides allow; Ask mode only gets read-risk MCP tools.
- Manual `POST /api/v1/mcp/invoke` remains for admin/debug (not the readiness bar).
- PC workspace still uses VS Code `local_*` — do not point API-container filesystem MCP at user disks.

## Where to look in the repo

```
apps/api/src/ai_hub_api/routers/chat.py     # HTTP entry
apps/api/src/ai_hub_api/services/chat.py   # full turn orchestration
packages/agents/                           # personas + tools + phase_plan
packages/skills/skills_catalog/            # playbook files
packages/llm/                              # model router / tiers
packages/memory/                           # Working Profile
```

See also: [agents.md](agents.md), [architecture.md](architecture.md). Russian: [request-flow.ru.md](request-flow.ru.md).
