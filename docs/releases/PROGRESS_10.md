# PROGRESS — Prompt 10 (Skills platform + execution evaluation)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | user PROMPT 10 (skills lifecycle / runtime / evals / supply chain) |
| Status | **DONE_WITH_LIMITATIONS** |
| Live chat E2E (selection steers tools) | **NOT RUN** (G-11) |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–10 uncommitted) |

## Scope

Managed, versioned, evaluable skills: lifecycle, hybrid-light selection with deps, supply-chain hardening, expanded execution suites, admin inspect + selection explain, CI evals. Do not claim live chat tool-steering GA.

## Findings

| Item | Result |
|------|--------|
| G-11 live chat E2E | **Open / Partial** — unit+CI PASS; live **NOT RUN** |
| Auto-approve without eval | **Mitigated** — lifecycle `approve` requires reviewed + eval evidence |
| Community skills trusted by default | **Mitigated** — quarantine until review |
| Package code execution | **Denied** — body is prompt text only |

## Implemented

- Manifest: `validated` status, semver check, timeout/budget, I/O schemas, providers, source_uri, signature/revoked
- `lifecycle.promote` + `POST /api/v1/skills/{id}/lifecycle` (owner/admin)
- `deps.resolve_dependencies` — cycles / version pins; selection expands deps + warnings for unsafe pins
- Supply chain: size limits, hash mismatch, revocation, import validate API
- Execution suites: security, debugging, meetings, planning, SQL migrations (+ prior priority set)
- Eval dashboard separates selection vs execution; compare API retained
- Admin UI `/skills` — installed/approved list, selection preview reasons, eval summary
- Docs: AUTHORING + TRUST updated

## Tests

| Command | Result |
|---------|--------|
| `pytest tests/test_skills_lifecycle_deps.py tests/test_skills_platform.py tests/test_skills_execution_evals.py tests/test_skills_permissions.py -q` | **37 passed** |
| Live chat E2E skill→tools | **NOT RUN** |

## Security impact

- Skills cannot self-grant permissions or execute package code
- Imported quarantine + stripped permissions; revoke blocks promote
- Approve path fail-closed without eval evidence

## Migration

- Persist lifecycle by editing `manifest.yaml` (API changes are in-memory until reload/disk write)
- Add `execution.yaml` for any skill before claiming execution quality
- Treat first_party `approved` on disk as shipped-reviewed; imports still quarantined

## Known limitations

- No embedding semantic ranker (keyword + intent only; “hybrid” = metadata filter + intent + deps)
- Multi-version skill store still advisory (pins warn on mismatch)
- Lifecycle API does not rewrite disk manifests
- Live chat that selection changes executed tools: **NOT VERIFIED** (G-11)

## Next

Prompt **11**. Optional: chat E2E fixture proving `applied_skills` ↔ tool matrix.
