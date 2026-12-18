# Implementation roadmap

**Audit date:** 2026-12-18  
**Rule:** no mass rewrite; characterization tests before splits; no fake success.

Phases depend on prior gates. Priority mirrors audit P0–P3.

---

## P0 — Safety & verifiability (start here)

| ID | Work | Depends | Exit criteria |
|----|------|---------|---------------|
| P0.1 | RLS fail-closed + worker/`get_db` always set `app.hub_id` | — | Postgres tests: unset GUC → empty/deny; set GUC → scoped |
| P0.2 | Characterization tests for `POST /api/v1/chat` (ask/agent, tool deny, budget 402) | — | Frozen golden behaviors before chat.py splits |
| P0.3 | Capability matrix honesty: CI job for vscode `tsc`; document what CI does not run | — | QUALITY_BASELINE updated; extension compiles in CI |
| P0.4 | `local_run` risk class: approval or argv allowlist path; scrub env | P0.2 | Policy tests deny free shell without approval |
| P0.5 | Align backup/restore scripts + ops docs | — | One documented restore path dry-runnable |

**Next technical stage after this audit:** **P0.1 + P0.2** (RLS + chat characterization). Do not start MCP-in-chat or doc renderer rewrite until these land.

---

## P1 — Core product planes

| ID | Work | Depends | Exit criteria |
|----|------|---------|---------------|
| P1.1 | Tool Execution Plane skeleton (registry + risk + audit) wrapping existing native tools | P0.2 | Native tools registered; chat uses registry without behavior change |
| P1.2 | MCP SDK v2 + chat inject (memory/stdio/http) | ADR-003 | **Landed baseline:** discover→grant→chat tool call (see `tests/test_mcp_chat_loop.py`); remaining: long-lived session pool, OAuth 2.1 UX, sandbox worker |
| P1.3 | Split `doc_tool` renderers; typed slide/doc schema; keep gates | P0.2 | Unit tests per format; no behavior regression on md/csv |
| P1.4 | Artifact preview QA (minimal): pptx unzip structure checks + optional PDF later | P1.3 | Fail gate on empty slides / missing relationships |
| P1.5 | VS Code: extract webview assets; Markdown sanitize; sync EXT_VERSION | P0.3 | Sidebar renders fenced code; version single-sourced |
| P1.6 | Delete `_monolith_snapshot.py` after import proof | P0.2 | Tree smaller; CI green |
| P1.7 | Extract chat orchestration module (phase runner + gates) behind facade | P0.2, P1.1 | Line count chat.py ↓ without API break |

---

## P2 — Skills, tasks, ops depth

| ID | Work | Depends | Exit criteria |
|----|------|---------|---------------|
| P2.1 | Skill manifests enforced at load; trust/provenance fields | — | Invalid skill rejected |
| P2.2 | Fix agent→skill id mapping; catalog consistency test | P2.1 | No dangling skill ids |
| P2.3 | Real multitask handlers beyond echo; worker extract_memory or remove | P0 | Product capabilities match |
| P2.4 | Audit read API (role-gated) + retention note | P0.1 | Owner can list recent actions |
| P2.5 | Secrets: remove stub “test” or implement real probe | — | No fake OK |
| P2.6 | Bot/extension smoke tests in CI | P0.3 | Minimal green jobs |

---

## P3 — Autonomy & launch

| ID | Work | Depends | Exit criteria |
|----|------|---------|---------------|
| P3.1 | Production change risk class + approvals + post-action verify | P0.4, P1.1 | No unbounded 24/7 remediations |
| P3.2 | Streaming chat (API + VS Code) | P1.5 | Product flag → ready when proven |
| P3.3 | Integration/Event plane (webhooks) | P1.1 | Idempotent ingest |
| P3.4 | Launch packaging / public narrative | docs honesty | Matches QUALITY_BASELINE |

---

## Explicitly deferred

Temporal, Kafka, Kubernetes, SSO/MFA, payments, semantic index v1, hundreds of community skills without review — until P0–P1 exit criteria met and a measured need appears.

---

## Minimal value E2E (product proof)

1. VS Code Agent + bridge online → `local_grep` + small `local_apply_patch` + review UX clarity.  
2. Same continuum visible in Web.  
3. Usage line increments.  

Track as acceptance for “platform useful” before PPTX visual QA or MCP-in-chat GA.
