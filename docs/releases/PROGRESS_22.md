# PROGRESS — Prompt 22 (Open-source / community release readiness)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | user PROMPT 22 |
| Repos | **AI-HUB** + **AI-HUB-IDE** |
| Status | **DONE_WITH_LIMITATIONS** |
| Docs / templates / policies | **PASS** |
| One-command contrib check (IDE extension) | **PASS** (`dev_check` → 39 tests) |
| `check_docs_ru` | **PASS** (closed 6 pre-existing gaps) |
| Live UI screenshots from current build | **NOT RUN** |
| Cosign / signed stable | **UNVERIFIED** |
| Trademark counsel | **UNVERIFIED** |
| Commercial support/SLA | **absent** (documented) |
| Push | not performed |

## Scope

Public-ready OSS surface: README honesty, legal/notices pointers, CONTRIBUTING/CoC/SECURITY, Issue/PR templates, maintainers map, community policies, reproducible contributor path, ADR index — without inventing GA, SLA, or signed releases.

## Implemented (Hub)

- README EN/RU: who-for, architecture diagram, limitations, community/doc links, secrets-from-template only
- `MAINTAINERS(.ru)`, `CODE_OF_CONDUCT.ru`, `docs/community/*` (SUPPORT, TRIAGE, RELEASE_CADENCE, DEPRECATION, COMPATIBILITY, OSS_READINESS)
- `.github/ISSUE_TEMPLATE/good_first_issue.yml` + support contact links
- `.devcontainer/` + `scripts/dev_check.sh|.ps1`
- ADR index; missing `.ru.md` pairs for channels/architecture/ux/release templates
- G-21 **Partial** in commercial gap register

## Implemented (IDE)

- `CONTRIBUTING`, `CODE_OF_CONDUCT`, `MAINTAINERS`, `CHANGELOG`, community policies, Issue/PR templates
- `scripts/dev_check.*`; README honesty (no desktop screenshot claims)
- `SECURITY.ru`; OSS_READINESS checklist

## Tests / checks

| Command | Result |
|---------|--------|
| IDE `.\scripts\dev_check.ps1` | **OK** (39 passed) |
| `python scripts/check_hub_ide_contract.py` | **OK** |
| `python scripts/check_docs_ru.py` | **OK** |
| Full Hub `dev_check` (`uv run pytest` full) | **NOT RUN** here (`uv` trampoline issue on this host; path documented) |
| Live screenshot capture | **NOT RUN** |
| License counsel / Cosign publish | **UNVERIFIED** |

## Acceptance residual

A new contributor can follow README → `dev_check` / CONTRIBUTING for a small extension or docs PR. A pilot operator uses `secrets.env.example` + deploy docs without undocumented maintainer secrets. Remaining blockers for “promote as mature OSS GA”: live UI screenshots, Cosign evidence, trademark review, and existing product Partial gaps (G-12…G-20).
