# Technical debt register

**Audit date:** 2026-12-18  
Severity: `P0` blocker / security-critical · `P1` product correctness · `P2` maintainability · `P3` polish.

| ID | Sev | Problem | Impact | Fix direction | Tests needed |
|----|-----|---------|--------|---------------|--------------|
| TD-001 | P0 | Worker / non-auth DB sessions may omit `app.hub_id` while RLS allows all rows when GUC unset | Cross-hub visibility / stale recovery scans all hubs if multi-hub DB | Always set GUC in worker & all session factories; tighten RLS policy; fail closed if unset | Postgres RLS tests with/without GUC |
| TD-002 | P0 | `local_run` = shell string + regex deny; copies process env | Arbitrary command exec on user PC for Agent modes | Argv-based ops, capability split, sandbox/worktree, approval for exec, scrub env | Extension + policy integration tests |
| TD-003 | P1 | MCP not in chat tool loop | “MCP product” expectation vs REST-only | Tool registry + discovery → schema → ModelRouter tools → server-side grant re-check | Contract tests list/call + chat with mock STDIO |
| TD-004 | P1 | Hand-rolled MCP STDIO (no official SDK); process-per-call; stderr PIPE risk | Fragile runtime; future protocol drift | Evaluate MCP Python SDK (read v2 migration guide first); session lifecycle | STDIO e2e against reference server |
| TD-005 | P2 | Call-count gates still interim alongside factory QA | Weak decks if model ignores repair_hints | Keep structural QA mandatory; LO PDF job in CI; demote count gates when LO green | `pytest -m libreoffice` job |
| TD-006 | P1 | `chat.py` still orchestration-heavy (~1300 after mode/matrix extract) | High regression risk | Next: tool_exec loop, planner/worker phases, reply finalize | `test_chat_session_mode` + `test_chat_tool_matrix`; extend `/chat` char. |
| TD-007 | P2 | `doc_tool.py` still holds legacy OOXML + tool facade | Dual paths until legacy removed | Delete hand OOXML when golden parity proven; keep thin `doc_create` adapter | `AIHUB_ARTIFACT_LEGACY` off in CI |
| TD-008 | P2 | Extension host / visual snapshot tests thin | Regressions in activate/bridge | Add `@vscode/test-electron` smoke + theme snapshots | CI job on win/linux |
| TD-009 | P1 | Pending edits write before Accept | Misleading Cursor-like UX | Soft staging or clear UI copy; keep rollback | editReview unit tests |
| TD-010 | P1 | Backup/restore docs ≠ scripts | Ops failure on restore | Align scripts + docs; one supported path | Script dry-run in CI |
| TD-011 | P1 | CI gaps: no extension/bot/chat E2E; most tests SQLite | False confidence | Add tsc job; Postgres RLS; chat smoke | Expand CI matrix |
| TD-012 | P2 | `_monolith_snapshot.py` dead (~2046) | Noise, drift | Delete after confirm unused | Import graph check |
| TD-013 | P2 | `ssh_tool.py` monolithic dispatcher | Coupling | Split registries per tool family | Existing policy tests + more |
| TD-014 | P3 | ~~SkillManifest not enforced at load~~ | Done: loader validates + trust review | Keep evals green on catalog changes | `test_skills_platform.py` |
| TD-015 | P2 | Builtin agents `skills=[agent_id]` often invalid | Dead skill binds | Map to real skill ids or empty | Catalog consistency test |
| TD-016 | P2 | Audit write-only | No ops visibility | Read API + retention policy | Authz tests |
| TD-017 | P2 | Secrets “test” stub; vault WIP | Fake validation | Real probe or remove | — |
| TD-018 | P2 | extract_memory / multitask echo | Misleading durable work | Implement or hide from UI | Worker honesty already |
| TD-019 | P2 | install.sh starts partial stack | Prod surprise | Document profiles; optional full install | — |
| TD-020 | P2 | EXT_VERSION 0.4.8 vs package 0.4.9 | Support confusion | Single source of truth | Build-time inject |
| TD-021 | P3 | Architecture LiteLLM/pgvector overclaim | Trust erosion | Docs honesty pass | — |
| TD-022 | P3 | Web chat page large; hook lint warnings | Maintainability | Split components | — |
| TD-023 | P3 | Open shared registration | Abuse surface | Invite-only flag | Auth tests |
| TD-024 | P3 | Default JWT/seed secrets in compose | Dev leak → prod | Fail startup if defaults in production | env_safety tests |
| TD-025 | P2 | Ops workflow primarily in-memory; DB upsert optional | Multi-process / restart loses open incidents | Wire `store.upsert_incident` on every transition; worker reclaim | Postgres incident lifecycle tests |
| TD-026 | P2 | Ops runbooks are simulated handlers | Real restart/deploy not executed | Bind L1 to vetted automation adapters with blast-radius caps | Contract tests per runbook + dry-run |

## Hypotheses (not measured)

- H1: One-hub-per-DB is common in prod → TD-001 severity drops operationally but remains a landmine.
- H2: Presentation complaints are majority renderer+gate, not missing skill text.
- H3: MCP SDK adoption is cheaper long-term than hardening hand-rolled JSON-RPC.
