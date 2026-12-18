# PROGRESS — Prompt 07 (Real coding agent: Issue → tested Draft PR)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | `tmp/prompts/07_HUB_CODING_AGENT.md` |
| Status | **DONE_WITH_LIMITATIONS** |
| Live disposable GitHub repo / LLM codegen | **NOT RUN / not shipped** |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–07 uncommitted) |

## Scope

Replace triage-note-only Draft PR path with mandatory isolated tests before any PR; webhook verify/dedupe; allowlist; clarification; token isolation; no auto-merge/deploy.

## Findings

| Item | Result |
|------|--------|
| G-04 tests_run=false triage-only | **Mitigated** for fixture path — PR only after pytest pass |
| G-05 echo for non-GitHub | **Still open** (out of scope for GitHub issue path) |
| Live GH App install / disposable repo | **NOT RUN** |
| Full container sandbox (no net namespace) | Soft isolation only |

## Implemented

### Coding agent (`packages/integrations/.../coding_agent/`)
- `policy.py` — repo allowlist, injection scrub, high-risk paths
- `clarify.py` — missing/unsafe acceptance criteria
- `plan.py` — durable plan (files/tests/risk/permissions; auto_merge=false)
- `sandbox.py` — ephemeral workspace, pinned SHA, path-limited writes, pytest with scrubbed env (`sys.executable`), no GH token
- `scans.py` — secret scan + redaction
- `publisher.py` — trusted Draft PR publish + branch reconcile; 401 → revoked
- `orchestrator.py` — full gate pipeline; `skip_tests` forbidden

### Fixture
- `fixtures/coding_demo/` — broken `greet` → agent fix → tests pass

### Integration points
- `github_workflow.run_issue_to_draft_pr` delegates to coding agent
- Handler requires `tests_run` + `tests_passed` for `ok=true`; clarification → `needs_approval`
- TaskService injects `task_id` / acceptance; token still only at execute
- Intake plan steps updated; docs (+ru)

## Tests

| Command | Result |
|---------|--------|
| `python -m pytest tests/test_coding_agent_workflow.py tests/test_github_issue_draft_pr.py -q` | **16 passed** |
| Live GitHub disposable repo E2E | **NOT RUN** |
| Worker kill mid-publish against live API | **NOT RUN** |

Covered in unit/fixture: webhook signature + duplicate delivery, pinned SHA checkout, sandbox run, success→draft PR, fail→no PR, token isolation, revoked 401 mapping, allowlist deny, clarification, skip_tests forbidden.

## Security impact

- Untrusted issue text scrubbed; cannot set allowlist via injection
- Test/agent child env strips GitHub/cloud tokens
- High-risk paths require explicit opt-in
- No auto-merge/deploy

## Migration / config

- Set `AIHUB_GITHUB_REPO_ALLOWLIST` for non-fixture live attempts
- `AIHUB_CODING_USE_FIXTURE=1` for CI/dev sandbox (default when mock)
- Do not set `AIHUB_CODING_LIVE_CLONE` until clone+LLM path is wired

## Known limitations

- Implement step is **fixture/deterministic**, not an LLM coding agent (`capabilities.llm_codegen=false`)
- Live git clone of customer repos not configured (fails closed)
- Soft sandbox (temp dir), not gVisor/Docker-without-socket proof
- GitLab adapter not started

## Next

Prompt **08**. Optional: disposable GH repo CI job + LLM-backed implement behind approval.
