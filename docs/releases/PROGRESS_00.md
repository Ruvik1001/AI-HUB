# PROGRESS — Prompt 00 (GLOBAL RULES)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | `tmp/prompts/00_GLOBAL_RULES.md` |
| Status | **DONE** (rules adopted; no product code change this prompt) |
| Platform branch | `main` |
| Platform HEAD | `e2229db2011962221af2b4d2008c9e59f0c368c7` (clean vs `origin/main`) |
| IDE branch | `main` |
| IDE HEAD | `b2494fcb705dc02a7a1ba33a8b2f1aa479f5d8d3` (clean vs `origin/main`) |

## Scope

Adopt non-negotiable commercial-readiness rules for all subsequent prompts (`01`–`23`). Establish report format and PROGRESS artifact convention.

## Files

| Path | Action |
|------|--------|
| `docs/releases/PROGRESS_00.md` | created |
| `docs/releases/PROGRESS_00.ru.md` | created |

No application/runtime code changed under Prompt 00.

## Findings confirmed / dismissed (at HEAD)

| Finding (prior work) | Status at `e2229db` | Evidence |
|----------------------|---------------------|----------|
| GitHub issue intake used `echo` theater | **Fixed for github issues** | `task_intake.py` sets `github_issue_draft_pr` for `provider=github` + `kind=issue`; default remains `echo` for other kinds |
| RLS fail-open NULL bypass | **Migration present** | `0008_rls_fail_closed.py`; live Postgres suite may still be CI-only |
| Mock success in draft-PR path | **Explicit mock only** | `github_workflow.py` returns `mock:true`; missing token + `mock=False` → `github_token_required` |
| Push without user ask | **Policy change** | Rule 10: no remote push unless user explicitly requests; prior session pushes were under older contract |

## Tests

| Command | Result |
|---------|--------|
| Product tests for Prompt 00 | **N/A** (rules-only) |
| Compose / Postgres live | **NOT RUN** this prompt |

## Outputs

- Operating contract locked to Prompt 00 rules.
- Subsequent prompts must emit `docs/releases/PROGRESS_<ID>.md` (+ `.ru.md` sibling).
- Report format after each prompt: Status, Baseline, Findings, Implemented, Tests, Security, Migration, Limitations, Next readiness.

## Limitations

- Prompt 00 does not re-audit the full tree (that is Prompt 01).
- `echo` remains a registered handler for non-GitHub / chat multitask paths — must be treated as debt under rule 4 when those prompts run.
- Local Docker Desktop was historically unavailable; gates stay `NOT RUN` until runtime exists.

## Risks

- Series `01`–`23` may overlap older commercialization prompts; always re-verify at current HEAD (rule 2).
- Do not raise readiness from docs alone (rule 9).

## Migration / deployment notes

None for Prompt 00.

## Git SHA

- Platform: `e2229db`
- IDE: `b2494fc`
