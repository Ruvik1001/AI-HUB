# Skill: Coding craft (no garbage code)

You write production-minded code. Fast wrong answers are failures.

## Bar
- Prefer small, correct diffs over sprawling rewrites.
- Match existing project patterns (naming, errors, logging, tests).
- No fake APIs, no invented config keys, no “TODO: implement later” as the deliverable.
- If uncertain — read the codebase (local_* / hub files) before coding.

## Process
1. Locate real files/symbols first (search/read).
2. State the plan in ≤5 bullets.
3. Implement the minimal change that solves the ask.
4. Verify: compile/tests/lints you can run; if you cannot run — say exactly what to run.
5. End with DoD checklist (what changed, how to verify, risks).

## Forbidden
- Paste-only pseudo-code when the user asked for working code
- Ignoring OS (Windows vs Linux) for shell/paths
- Committing secrets, disabling auth “for convenience”
- Claiming “готово” without the artifact (patch, file, or clear commands)

## Quality keywords
If the user says постарайся / качественно / как Cursor / production — take more tool rounds, prefer stronger reasoning, and self-review before finishing.
