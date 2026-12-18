# GitHub Issue → tested Draft PR

## What ships

1. Issue webhook (HMAC verified) → Hub Task with handler `github_issue_draft_pr` (not `echo`); delivery dedupe by provider event id.
2. Task starts in **WAITING_APPROVAL** — no Draft PR until a human approves.
3. On execute (coding agent):
   - Repo allowlist + prompt-injection scrub on issue text
   - Clarification gate when acceptance criteria missing/unsafe
   - Durable plan (files/tests/risk/permissions); **auto-merge/deploy always false**
   - Ephemeral sandbox checkout of pinned base SHA (fixture repo today; live clone opt-in later)
   - Deterministic/fixture implement step with path limits; tool calls recorded
   - **Isolated tests** with scrubbed env (no GitHub token in test process)
   - Secret scan; redact evidence
   - **Only if tests pass:** trusted publisher opens **draft** PR (token injected here only)
4. Failed tests → `ok=false`, no PR URL, actionable diagnostics.
5. Branch name stable (`aihub/issue-{n}-…`); existing branch/PR reconciled on retry where possible.
6. Mock publish (`mock:true`) is allowed **only after real local sandbox tests pass**.

## Partial / not yet

| Capability | Status |
| --- | --- |
| Fixture sandbox + pytest gate | **PASS** |
| Live disposable GH repo clone + LLM codegen | **NOT RUN / not shipped** (`capabilities.llm_codegen=false`) |
| GitLab adapter | Not started (contracts kept provider-shaped) |
| Docker/network-namespace hard isolation | Soft (temp dir + env scrub + no Docker socket); full container **NOT RUN** |
| Auto-merge / deploy | **Disabled** by default |

## Config

| Env | Meaning |
| --- | --- |
| `AIHUB_GITHUB_REPO_ALLOWLIST` | Comma repos or `*` (required for non-fixture live) |
| `AIHUB_CODING_USE_FIXTURE` | Force fixture sandbox |
| `AIHUB_CODING_LIVE_CLONE` | Opt into live clone path (not fully wired) |
| `AIHUB_INTEGRATIONS_MOCK` | Mock OAuth/publish after tests |

## Evidence

- `packages/integrations/.../coding_agent/`
- `packages/integrations/.../fixtures/coding_demo/`
- `tests/test_coding_agent_workflow.py`, `tests/test_github_issue_draft_pr.py`
