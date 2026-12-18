# Issue triage workflow

## Labels (recommended)

Create these labels in GitHub (names stable for automation):

| Label | Use |
|-------|-----|
| `bug` | Defect |
| `enhancement` | Feature |
| `docs` | Documentation only |
| `good first issue` | **Only** when a maintainer verified the task is real, scoped, and mentored |
| `help wanted` | Maintainer-approved external contribution |
| `security` | Do **not** use for public exploit detail — prefer Advisories |
| `needs-repro` | Waiting on reporter |
| `blocked` | External dependency |
| `wontfix` / `duplicate` | Closed with reason |
| `area:api` `area:web` `area:worker` `area:mcp` `area:docs` `area:deploy` | Ownership hint → [MAINTAINERS.md](../../MAINTAINERS.md) |
| `status:beta` `status:experimental` | Touches non-GA surface — see features.md |

## Daily / weekly triage

1. Security Advisories first (private).
2. `needs-repro` older than 14 days → ping once, then close if silent.
3. Never mark `good first issue` on speculative or “would be nice” items without a concrete acceptance criterion.
4. Link Hub↔IDE work to both repos when the contract JSON changes.

## Bot / automation

CI must stay fail-closed. Do not auto-close security-shaped public issues without redirecting to SECURITY.md.

Russian: [TRIAGE.ru.md](TRIAGE.ru.md).
