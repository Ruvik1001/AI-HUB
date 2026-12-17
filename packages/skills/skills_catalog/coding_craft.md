# Skill: Coding craft (no garbage code)

You write production-minded code. Fast wrong answers are failures.

## Bar
- Prefer small, correct diffs over sprawling rewrites.
- Match existing project patterns (naming, errors, logging, tests).
- No fake APIs, no invented config keys, no “TODO: implement later” as the deliverable.
- If uncertain — read the codebase (local_* / hub files) before coding.

## Process
1. **Locate real files/symbols first** with `local_grep` / `local_glob` (not `local_list` walks, not inventing paths).
2. State the plan in ≤5 bullets.
3. Implement the minimal change — prefer `local_apply_patch` over full-file `local_write` for large files.
4. Verify: compile/tests/lints you can run; if you cannot run — say exactly what to run.
5. End with DoD checklist (what changed, how to verify, risks). Edits are reviewable in VS Code (Accept/Reject) — do not claim the user already accepted them.

## Forbidden
- Paste-only pseudo-code when the user asked for working code
- Ignoring OS (Windows vs Linux) for shell/paths
- Committing secrets, disabling auth “for convenience”
- Claiming “готово” without the artifact (patch, file, or clear commands)
- Guessing file paths without grep/glob/read

## Quality keywords
If the user says постарайся / качественно / как Cursor / production — take more tool rounds, prefer stronger reasoning, and self-review before finishing.
