# Implementation phases

| Phase | Status | Notes |
|---|---|---|
| 0 Foundation | done | MIT, README RU/EN, Compose, CI, docs+assets |
| 1 Auth/tenancy | done | JWT, roles, audit, Alembic baseline, isolation tests |
| 2 LLM/chat/budgets | done | tiers, BudgetGuard, session modes, usage ledger |
| 3 Web UI | done | Next.js login, chat, mode/agent, budget, profile |
| 4 Memory + Working Profile | done | upsert/search/forget, YAML export/import |
| 5 Telegram | done | aiogram bot + continuum endpoints |
| 6 Voice | done | voice → stub STT → same conversation |
| 7 MCP Manager | done | catalog, grants, deny audit |
| 8 Agents + router | done | 40+ niche agents, Multitask → tasks |
| 9 Projects | done | remote index + local metadata-only |
| 9b VS Code bridge | done | extension + local-bridge redaction |
| 10 Tasks | done | FSM, confirm, resume, notify channels |
| 11 Install/Ansible/secrets | done | install/update/healthcheck, wizard cards |
| 12 Operator + usage export | done | owner-only Operator Mode, CSV/JSON |

Sensitive Operator exploit packs remain stubbed by design until the repo is private.
