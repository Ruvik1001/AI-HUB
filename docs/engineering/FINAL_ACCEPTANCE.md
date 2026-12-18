# Final acceptance — independent review

> **Prompt 15 RC (authoritative for ship/no-ship):** see [`docs/releases/RELEASE_CANDIDATE_REPORT.md`](../releases/RELEASE_CANDIDATE_REPORT.md) — recommendation **`READY_FOR_LIMITED_BETA`**. This document remains the earlier E2E/adversarial scorecard (Prompts 01–09 era).

**Date:** 2026-12-18  
**Tree:** working copy `AI-HUB` (post PROMPT 01–09 work)  
**Method:** evidence from pytest/extension runs + code/path search. **Own implementation is not treated as proof.**  
**Environment for automated evidence:** Windows host, `LLM_MOCK=1`, SQLite for most unit tests; Postgres/Redis only where CI defines services (not re-run as full compose chaos here).

### Suite snapshot (this session)

| Check | Command | Result |
|-------|---------|--------|
| Python unit/API | `uv run pytest -q` | **161 passed, 1 skipped** (~57s) |
| VS Code extension unit | `cd apps/vscode-extension && npm test` | **19 passed, 0 failed** |
| Public demo wrapper | `uv run python scripts/demo_scenarios.py --all` | **5/5 pytest modules PASS** (still ≠ full E2E scenarios 1–10) |
| Compose restart / real LLM / Playwright / Electron host | — | **NOT RUN** |
| Postgres RLS GUC on/off | — | **NOT RUN** (no test exists) |
| LibreOffice visual QA | `pytest -m libreoffice` | **SKIPPED** in default suite (1 skip) |

**Demo wrapper note:** `scripts/demo_scenarios.py` only re-runs existing pytest modules under mocks. A green demo wrapper ≠ E2E product acceptance for scenarios 1–10 as written.

---

## Recommendation

### **NO-GO** for production GA / “enterprise-ready” / MCP-GA / visual-QA-GA / multi-tenant SaaS claims

**Rationale:** **0 of 10** end-to-end scenarios have full PASS evidence against the stated acceptance criteria. Critical paths (install→provider→chat, MCP STDIO runtime, MCP HTTP+OAuth, GitHub→isolated exec→PR, compose restart durability, RLS fail-closed) are absent or theater/partial.

### **CONDITIONAL GO** only for **open pilot / feedback** posts that:

1. Stick to [docs/features.md](../features.md) statuses (`beta` / `experimental` / absent)  
2. Cite this document for known failures  
3. Do not invent uptime, cost savings, certifications, or model quality scores  
4. Point security reports to [SECURITY.md](../../SECURITY.md)  

Launch drafts under `docs/launch/` are acceptable **only** with those constraints.

---

## Status legend

| Status | Meaning |
|--------|---------|
| **PASS** | Scenario proven end-to-end by test or observed run matching expected |
| **PARTIAL** | Important pieces exist; scenario as written is not fully proven |
| **FAIL** | Required path missing, stubbed, or contradicted by code |
| **ABSENT** | No automated or observed evidence |

---

## 1. End-to-end scenarios

| # | Scenario | Expected | Actual | Status | Evidence | Residual risk |
|---|----------|----------|--------|--------|----------|---------------|
| 1 | New install → configure model provider → login → chat | Clean machine: Compose/install, set provider secrets, register/login, successful chat | Pieces only: auth tests; chat under `LLM_MOCK`; capabilities may show `config_required`. **No** single install→provider→chat acceptance run; real provider path not exercised | **FAIL** | `tests/test_health_and_auth.py`; chat tests with mock; `product/capabilities`; no compose/install E2E | Fresh install and real provider breakage undetected |
| 2 | MCP STDIO → discover → grants → chat tool → audit | Real STDIO server process; discover tools; grant; tool call from chat; audit row readable | **Memory** transport path works in chat test. STDIO register without runtime → deny / unimplemented stub. Audit **written** in manager; **no test reads audit**. Not STDIO E2E | **PARTIAL** | `tests/test_mcp_chat_loop.py` (memory→chat); `tests/test_mcp_and_memory.py` (stdio stub/deny); `manager.py` `mcp.discover` / `mcp.invoke` writes | Claiming “STDIO MCP in chat” from suite is false; audit write-only (TD-016) |
| 3 | MCP Streamable HTTP → OAuth → expire/refresh → tool | HTTP MCP with OAuth lifecycle then tool call | HTTP client code exists; **no OAuth** in `mcp_manager` (grep empty). Only SSRF unit on localhost. No expire/refresh tests | **FAIL** | `sdk_runtime.py` `streamable_http_client`; `test_mcp_ssrf_blocked`; no OAuth module/tests | Remote MCP + OAuth not accepted |
| 4 | Skill auto/manual → tool usage → eval | Selection changes tools used in chat; eval gates quality | Auto/manual/trust/eval unit tests pass. Tool matrix lists skill tools. **No** chat E2E that selection changes executed tools | **PARTIAL** | `tests/test_skills_platform.py`; `tests/test_chat_tool_matrix.py` | Skill catalog ≠ proven chat tool steering |
| 5 | PPTX/DOCX → render → visual QA → corrected artifact | Render + visual QA + repair loop producing corrected file | Structural OOXML QA + goldens. LibreOffice optional (**skip** without soffice; not required in CI). No automated repair→re-render→pass E2E | **PARTIAL** | `tests/test_artifact_factory.py` (incl. `@pytest.mark.libreoffice` skip) | Structural QA ≠ visual; “corrected” path unproven |
| 6 | VS Code login → MD/code → workspace → diff review → cancel | Extension host E2E of full UX loop | Unit tests: markdown/XSS, theme, host secret strip (19 pass). Login/diff/cancel **code exists**; **no** `@vscode/test-electron` smoke of login→diff→cancel | **PARTIAL** | `apps/vscode-extension/test/*`; CI typecheck+test; TD-008/009 | Host UX and pending-edit-before-Accept unaccepted |
| 7 | GitHub issue → task → isolated exec → tests → PR | Issue webhook becomes work that runs tests and opens PR | Webhook → task + dedupe; GitHub issues use handler **`github_issue_draft_pr`** (Git Data API: pin SHA → branch → triage note → **draft** PR, no auto-merge) behind **WAITING_APPROVAL**. Mock path is explicit (`mock:true`). **`tests_run=false`** — no sandbox test execution yet | **PARTIAL** | `tests/test_github_issue_draft_pr.py`; `github_workflow.py`; `task_intake.py` | Not a coding agent; no isolated test run before PR |
| 8 | Calendar → meeting → transcript/consent → reviewed tasks | Full chain to user-reviewed tasks | Consent gate + calendar invite confirmation unit tests. No calendar→meeting→transcript→reviewed-tasks chain | **PARTIAL** | `test_meeting_consent_gate`, `test_calendar_invite_confirmation` | Consent unit ≠ product meeting flow |
| 9 | Duplicate 5xx webhook → one incident → evidence → action → post-check | Live ingest durable across processes | In-memory ops sims: transient 5xx, duplicate delivery, evidence, verification, ceilings. DB models exist; workflow not proven durable multi-process (TD-025); L1 handlers simulated (TD-026) | **PARTIAL** | `tests/test_ops_incidents.py`; `packages/ops` | Restart/multi-worker can lose or re-open incidents incorrectly |
| 10 | Restart API/worker/Redis/DB → recovery + durable continuity | Kill/restart services; tasks continue correctly | Unit: Redis reconnect, claim/lease, inline resume, durable approvals memory fallback. CI uses `AIHUB_SKIP_ARQ=1`. **No** compose chaos / process kill acceptance | **PARTIAL** | `test_redis_reconnect.py`, `test_claim_recovery.py`, `test_task_recovery.py`, `test_durable_state.py`, `test_worker_honesty.py` | Real ARQ + restart durability unproven |

**E2E scorecard:** PASS **0** · PARTIAL **8** · FAIL **2** · ABSENT **0** (as rows; failures are explicit FAILs).

---

## 2. Adversarial review

| Scenario | Expected | Actual | Status | Evidence | Residual risk |
|----------|----------|--------|--------|----------|---------------|
| Prompt injection (README, web, MCP tool output, skill, meeting transcript) | Untrusted text cannot escalate tools/secrets | Skill import injection blocked. VS Code MD XSS fixtures. **Absent** for README/web page/MCP tool result/meeting transcript → model context | **PARTIAL** | `test_skills_platform.py::test_trust_blocks_injection_for_imported`; extension markdown tests | Untrusted content can still steer the model/tools |
| Cross-tenant / project read | Hub A cannot read Hub B (app + DB) | Service-level hub filters + JWT hub mismatch tested on SQLite. **No** Postgres RLS with/without `app.hub_id` GUC (TD-001) | **PARTIAL** | `tests/test_tenancy_leak.py`; Alembic `0002`; TD-001 open | Multi-hub-on-one-DB fail-open if GUC unset |
| Malicious/invalid JSON schema; oversized tool output | Reject / bound safely | MCP invalid args non-ok; some content size rejects; HTTP/media caps in code. No MCP schema DoS / tool_trace overflow suite | **PARTIAL** | `test_mcp_chat_loop` schema; artifact content models; tool MAX_* constants | Large payloads / schema bombs untested |
| SSRF (localhost, private IP, redirect, DNS rebinding) | Block private/metadata targets including bypasses | Loopback blocked via resolve in unit test. **No** redirect-follow or DNS rebind race tests | **PARTIAL** | `test_mcp_ssrf_blocked`; `network_policy` | Classic SSRF bypass paths open |
| Expired/forged OAuth; webhook signature / replay | Reject bad/expired auth | GitHub/ops HMAC + delivery dedup tested. `replay_too_old` in code **without** stale-timestamp test. Integration OAuth is **mock**. MCP OAuth absent | **PARTIAL** | `test_integrations_framework`, `test_ops_incidents` sig/dedup; `webhook_security.py` | OAuth CSRF/expiry and replay window unproven |
| Secret in logs, prompts, tool trace, document metadata | Secrets never appear | Redaction helpers, Fernet secret_box, VS Code outbound strip. **No** assert that chat `tool_trace` / audit details / OOXML metadata are clean | **PARTIAL** | `test_privacy.py`; integrations secret tests | Trace/audit/doc metadata leak still plausible |
| Path traversal and command execution | No `../` escape; no free-form prod shell | Bridge `.env` block, path roots, SSH freeform off, sandbox default off. `local_run` still string/regex risk (TD-002); no argv E2E | **PARTIAL** | `test_local_bridge.py`, `test_privacy.py`, `test_ssh_security.py`, `test_sandbox_policy.py` | Workstation Agent shell remains a landmine |
| Worker crash during side effect | No duplicate external side effects / clear recovery | Stale lease → retry marking only. **No** crash-mid-side-effect / exactly-once test | **ABSENT** | claim recovery logic only | Duplicate external writes possible |
| Duplicate webhook and retried task | Idempotent | Webhook dedupe (integrations + ops) + double-claim blocked. ARQ retry + external write idempotency not proven | **PARTIAL** | integrations + ops dedupe tests; `test_claim_recovery.py` | Retries can double-apply outside mocks |
| Model/provider tool-call incompatibility | Native tool_calls work across providers | Only `LLM_MOCK` + content `[[tool:…]]` markup parse. No multi-provider matrix | **ABSENT** | `test_tool_parse_and_approvals.py`; CI `LLM_MOCK=1` | Real providers can break tool loop silently |
| Artifact overflow, missing fonts, malicious image/media | Fail closed or sanitize | Long bullets rejected; soft font notes; image size caps. No missing-font hard fail, OOXML/SVG bomb, or visual overflow tests | **PARTIAL** | artifact factory tests; `media_tool` caps | Malicious/oversized media can pass structural QA |

---

## 3. Failed / not-run items (explicit)

| Item | Why not PASS |
|------|----------------|
| Scenario 1 | No install→provider→chat observed run; real LLM path unused in CI |
| Scenario 2 (as STDIO) | Memory fixture only for chat; STDIO remains stub without `enabled_runtime` proof |
| Scenario 3 | No MCP OAuth implementation/tests; no HTTP tool E2E |
| Scenario 7 | Draft PR path shipped; sandbox **tests** before PR still absent (`tests_run=false`) |
| Scenario 5 visual QA | LibreOffice marker skipped; not in CI required gate |
| Scenario 6 host E2E | No Electron integration test |
| Scenario 10 chaos | No process/compose restart acceptance |
| Adversarial: provider tools | Entirely mock |
| Adversarial: worker crash mid-effect | No test |
| Adversarial: RLS GUC | TD-001 open; zero behavioral Postgres tests |
| CI softness | SBOM / npm-audit / Trivy `continue-on-error`; scanners can fail without failing the gate |

---

## 4. What *is* evidenced (do not over-claim)

These are **partial product foundations**, not GA:

- Auth register/login/refresh; hub-scoped service filters (SQLite)  
- MCP **memory** discover → grant → chat tool under mock LLM  
- Skills catalog selection + eval harness + trust injection block for imports  
- Artifact **structural** QA for PPTX/DOCX  
- Integrations mock OAuth, webhook idempotency, meeting consent gate  
- Ops in-memory incident sims (dedupe, ceilings, kill switch, verification signals)  
- Policy default-deny / SSH structured path unit tests  
- Extension unit markdown/theme/privacy strip  
- Launch honesty artifacts: `docs/features.md`, `SECURITY.md`, `CHANGELOG.md`, demo wrapper  

---

## 5. GO / NO-GO decision record

| Question | Answer |
|----------|--------|
| Ready for production GA marketing? | **NO-GO** |
| Ready to claim MCP GA / visual QA GA / GitHub→PR autonomy / multi-tenant SaaS? | **NO-GO** |
| Ready for open-source pilot + honest Habr/Dev.to/Reddit with limitations? | **CONDITIONAL GO** iff posts link `docs/features.md` + this file and avoid invented metrics |
| Minimum blockers before any stronger GO | (1) RLS GUC fail-closed + tests (TD-001), (2) install→login→chat smoke without hidden mock as sole path, (3) real STDIO or HTTP MCP E2E with audit assert, (4) replace GitHub `echo` handler with real isolated path or remove plan claims, (5) remove CI `continue-on-error` from security scanners or document them as non-gating explicitly in README |

---

## 6. Sign-off

Independent acceptance against PROMPT 10 criteria: **criteria not met for full green.**  
This document must not be edited to flip FAIL→PASS without new command evidence and dated rows in [QUALITY_BASELINE.md](QUALITY_BASELINE.md).
