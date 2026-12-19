# Known limitations — RC 2026-12-18

Honesty constraints for pilots and marketing. Feature statuses in [docs/features.md](../features.md) still apply (`beta` / `experimental`).

## Platform

| Area | Limitation |
|------|------------|
| Multi-hub on one Postgres | RLS is **fail-closed** (empty `app.hub_id` → zero rows). Shared multi-hub in one DB remains **unsupported** for commercial deploy — use dedicated DB per hub |
| MCP | STDIO/HTTP paths are **beta**; OAuth MCP remote lifecycle not E2E-accepted |
| Artifact visual QA | Structural/golden path in CI; LibreOffice visual optional/skipped |
| Skills | Execution evals exist in suite; not a guarantee of live chat tool steering quality |
| Integrations | GitHub issues open **draft** PRs (triage note) after approval; no auto-merge; **no** sandbox test run yet — do not claim full coding agent GA |
| Ops incidents | In-memory/sim paths strong; multi-process durability needs staging chaos |
| LLM quality | Contract/unit PASS; live multi-provider tool matrix NOT RUN; mock evals must not be marketed as quality SLOs |
| Scale | Multi-node soak **not** in CI |
| Auto-migrate | Production must keep `AIHUB_AUTO_MIGRATE=0`; migrate job once per release |

## AI-HUB IDE

| Area | Limitation |
|------|------------|
| Claimed platforms | **linux-x64** and **windows-x64 overlay-packages** only |
| Electron IDE window / installers | **Not claimed**; local Electron build historically blocked (Node pin) |
| macOS / ARM | Not claimed |
| Update channel `stable` | Requires signing key; otherwise unsigned-preview only |
| Open VSX publish | Workflow documented; package **not** published this RC |
| Marketplace | Must never be used — Open VSX or bundled only |
| Branding | Independent Code-OSS distribution; not Visual Studio Code / Microsoft |

## Documentation / process

| Area | Limitation |
|------|------------|
| E2E scenarios 1–10 | Historical FINAL_ACCEPTANCE: 0 full PASS — do not contradict |
| Staging / prod digests | Procedures written; this RC did not promote digests |
| Backup / restore | Scripts + CI marker drill exist; drill asserts alembic head `0010_job_envelope` but is **not** a full Hub schema restore. Local Docker-down hosts: live drill **NOT RUN**. Do not claim production DR until staging dump restore + API smoke PASS |

## Acceptable pilot claims

- “Self-hosted AI-HUB Platform pilot (`0.2.0-pilot`) with automated unit/integration suite green.”
- “AI-HUB IDE overlay pins Code-OSS 1.151.0 (see IDE `UPSTREAM`); desktop installers not claimed.”
- “MCP and skills available under beta trust/grant policies.”

## Forbidden claims (until evidence changes)

- Enterprise multi-tenant SaaS ready
- MCP / visual QA / coding-agent **GA**
- Signed stable IDE installers for all OS
- Proven RPO/RTO without restore drill
- Any Microsoft Marketplace or VS Code trademark as own brand
