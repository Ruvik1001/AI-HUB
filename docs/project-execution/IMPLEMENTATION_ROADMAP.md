# Implementation roadmap — Prompt 01

**English** | [Русский](IMPLEMENTATION_ROADMAP.ru.md)

Each iteration stays small: local tests, EN/RU docs, commit, push, workflow verification on the new SHA. Do not start the next prompt until required checks are green or an external blocker is recorded.

Priorities follow the master contract: keep `main` working; isolate failure domains; security/data; backend tests; IDE installers; extension packaging; releases; local artifacts; deployment kit; staging E2E.

No releases and no destructive migrations in Prompt 01.

## Sequence

| Iter | Prompt | Scope | Gaps | Local tests | Docs |
|------|--------|-------|------|-------------|------|
| 01 | Audit baseline | this document set | inventory | already run; see BASELINE | `docs/project-execution/*` |
| 02a | Service architecture | document process boundaries; fail worker startup if role packages missing | G-P1-02, G-P1-09 start | worker unit + architecture check | architecture EN/RU |
| 02b | Isolate MCP STDIO from API | API enqueues/proxies; MCP process owns sessions | G-P0-02 | MCP failure test: API `/livez` after MCP kill | contracts EN/RU |
| 02c | Isolate coding sandbox / artifact heavy work | worker or sidecar; API no longer runs LibreOffice/sandbox inline | G-P0-02 | sandbox isolation test | same |
| 02d | Durable execution hardening | inbox on execute path; heartbeat loop; persist `LINK_CODES` | G-P1-03, G-P1-04 | duplicate delivery; two-process link code | JOBS docs |
| 03a | Auth RLS | `set_hub_rls` on login/register/refresh; Postgres test as `aihub_app` | G-P0-01 | live Postgres auth test | security EN/RU |
| 03b | Readyz + restore drill honesty | production readyz; drill asserts Alembic `0010`; refresh limitation docs | G-P1-05, G-P2-01, G-P2-05 | health tests; CI compose | KNOWN_LIMITATIONS |
| 03c | CI evidence | subset without `AIHUB_SKIP_ARQ`; keep skips reported | G-P1-08 | targeted integration | TEST_STRATEGY |
| 04a | IDE icons + apply branding leftovers | original icons; wire or remove `default-settings.json` | G-P1-06, G-P3-04 | overlay-docs + apply script test | branding EN/RU |
| 04b | Electron installer on GH runners | fix MSB8040 path; produce windows-x64 (and linux-x64) unsigned preview | G-P0-03 | workflow_dispatch electron-installer | desktop-distribution |
| 04c | Install/update/uninstall smoke | only then consider `claimed` | G-P0-03 | VM or documented runner smoke | smoke checklist filled |
| 05a | Extension product line | IDE `ai-hub` 0.5.4 as supported client; Factory version policy | G-P1-01 | contract check + npm test | api-matrix, CHANGELOG |
| 05b | VSIX package | `vsce package`; install into Code-OSS/VS Code | G-P1 VSIX | package + install smoke | extension README rewrite |
| 05c | Local Runtime lifecycle from IDE | detect/start with consent | G-P1-06 | local runtime client + process test | local-ai-pointer |
| 06 | Release automation | preview GitHub Release after green gates; unsigned labeled; SBOM/checksums; EN/RU notes | G-P1-07 | release.yml dry path | release notes |
| 07 | Local artifacts on this PC | copy VSIX + Windows installer + manifest + SHA-256 into `AI-HUB-COMPONENTS/artifacts/` | G-P0-03 | checksum verify | artifacts README |
| 08 | Deployment kit | staging scripts, secret handoff without printing secrets | kit | kit dry-run | deploy kit EN/RU |
| 09 | Staging deploy + acceptance | after user installs IDE/extension and grants access | E2E | live acceptance | final report |

## Rules for later iterations

1. Do not weaken CI to get green.
2. Do not claim Stable without signing if product policy requires it.
3. Do not market overlay ZIP as a desktop installer.
4. Keep Factory and IDE extensions distinct until the owner merges the product line.
5. Update `PROGRESS.md` with SHA, push URL, workflow run IDs after each iteration.

## Out of scope until owner input

- Branch protection enablement (G-P2-06).
- macOS/ARM claims (G-P3-03).
- Production secret rotation, DNS, destructive migrations.
- Open VSX publish tokens.
- Authenticode / notarization certificates.
