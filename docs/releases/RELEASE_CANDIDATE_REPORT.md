# Release candidate report — AI-HUB Platform + AI-HUB IDE

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Platform HEAD | `5bcda4b7064991acb58e0a20a3ca3b636b39374f` (`main`) |
| IDE HEAD | `749ee58a0200de9c64b9f18c2ee611502eaf26c5` (`main`) |
| Product | `0.2.0-pilot` (`/api/v1/product/capabilities`) |
| Extension | `0.5.3` (AI-HUB-IDE `extensions/ai-hub`) |
| Code-OSS pin | `1.107.1` / `994fd12f8d3a5aa16f17d42c041e5809167e845a` |
| Environment | Windows host evidence + GitHub Actions CI; `LLM_MOCK` for most unit paths |
| Recommendation | **`READY_FOR_LIMITED_BETA`** |

**Not used:** `PRODUCTION_READY` / unqualified GA. Staging digests, backup/restore drills, Electron IDE installers, and multi-hub Postgres RLS fail-closed were **not** proven on customer infrastructure.

---

## Final recommendation

### `READY_FOR_LIMITED_BETA`

**Allowed:** single-hub (or dedicated DB per hub) pilots; mock/configured LLM; bundled AI-HUB extension; Open VSX gallery consumption; unsigned IDE overlay **preview** artifacts; operators following documented runbooks.

**Not allowed without closing blockers in [SECURITY_FINDINGS.md](SECURITY_FINDINGS.md) / [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md):**

- Shared multi-hub Postgres without RLS fail-closed remediation
- Marketing “enterprise GA / MCP-GA / visual-QA-GA”
- Stable signed IDE Electron installers (credentials + smoke absent)
- Relying on backup/restore without a completed drill on the target topology
- Production STDIO MCP on host without container sandbox (policy already fail-closed; do not weaken)

Promote to **`READY_FOR_INTERNAL_PRODUCTION`** only after: restore drill PASS, staging immutable digest deploy PASS, rollback rehearsal PASS, and explicit RLS topology decision.

---

## Gate matrix

Legend: **PASS** / **FAIL** / **BLOCKED** / **NOT RUN** · Blocker: **P0** release-blocker · **P1** high · **P2** medium · **P3** low · **—** none

| # | Gate | Status | Evidence | Command | Report / artifact | Owner | Blocker |
|---|------|--------|----------|---------|-------------------|-------|---------|
| 1 | Clean checkout → deps → lint/typecheck/tests | **PASS** | Ruff clean; pytest **291 passed, 2 skipped** (~90s); arch check OK; IDE extension **26** + update **9** tests | `ruff check apps packages`; `python -m pytest -q`; `python scripts/check_architecture.py`; IDE `npm test` / `npm run test:update` | This report; CI history | Platform / IDE | — |
| 2 | Clean local Compose start | **NOT RUN** | `docker compose … config` **EXIT 0**; full `up` + smoke not executed this RC | `docker compose -f deploy/docker/docker-compose.yml config --quiet` | [OPERATIONS_HANDOVER.md](OPERATIONS_HANDOVER.md) | Ops | P2 until drill |
| 3 | Fresh database migration | **NOT RUN** | Migrate job + `AIHUB_AUTO_MIGRATE=0` documented; no empty-Postgres apply in this session | `./deploy/scripts/migrate.sh` (staging) | [MIGRATIONS.md](../operations/MIGRATIONS.md) | Ops | P2 |
| 4 | Tenant/project isolation negative tests | **PASS*** | Hub/project grant + tenancy unit tests green (**90** subset incl. tenancy/MCP) | `pytest tests/test_tenancy_leak.py tests/test_mcp_authz_grants.py -q` | [SECURITY_FINDINGS.md](SECURITY_FINDINGS.md) SF-01 | Security | *P0 if shared multi-hub PG |
| 5 | MCP security regression | **PASS** | Authz, outbound/SSRF pin, STDIO sandbox unit suite | `pytest tests/test_mcp_*.py tests/test_outbound_policy.py -q` | docs/security/* | MCP | — |
| 6 | Sandbox escape / resource limits | **PASS** (unit) / **NOT RUN** (host escape) | Fail-closed production profile + adapter tests; no adversarial container breakout lab | `pytest tests/test_mcp_stdio_sandbox.py tests/test_sandbox_policy.py -q` | MCP_STDIO_SANDBOX.md | MCP | P1 residual misconfig |
| 7 | MCP failure/cancel/restart recovery | **PASS** | Runtime lifecycle tests | `pytest tests/test_mcp_runtime_lifecycle.py -q` | MCP_OPERATIONS.md | MCP | — |
| 8 | Long-running jobs after worker kill | **PASS** (unit) / **NOT RUN** (compose kill) | Claim/lease/durable fault tests | `pytest tests/test_jobs_durable_faults.py tests/test_claim_recovery.py tests/test_task_recovery.py -q` | JOBS_AND_RECOVERY.md | Worker | P2 |
| 9 | Artifact golden + visual QA score | **PASS** (structural) / **NOT RUN** (LibreOffice visual) | Visual QA tests; `@libreoffice` **1 skipped** | `pytest tests/test_artifact_visual_qa.py tests/test_artifact_factory.py -q`; `pytest -m libreoffice` | RENDERING_AND_VISUAL_QA.md | Artifacts | P2 |
| 10 | Skills execution eval suite | **PASS** | Execution vs selection scores in unit suite; sample report | `pytest tests/test_skills_execution_evals.py tests/test_skills_platform.py -q` | SAMPLE_EVALUATION_REPORT.md | Skills | — |
| 11 | API/worker load smoke | **NOT RUN** | Performance baseline doc only | Staging k6/hey per PERFORMANCE_BASELINE | PERFORMANCE_BASELINE.md | SRE | P2 |
| 12 | Backup → clean restore → smoke | **NOT RUN** | Scripts + checksum path exist; **drill not run** | `backup.sh` / `restore_drill.sh` | UPGRADE_AND_ROLLBACK.md | Ops | **P0** for internal prod |
| 13 | Staging deploy immutable digests | **NOT RUN** | Release workflow/checklist exist; no staging digest promote this RC | Release workflow + compose digest pin | RELEASE_CHECKLIST.md | Ops | **P0** for internal prod |
| 14 | Rollback / forward-fix rehearsal | **NOT RUN** | Documented; not rehearsed | UPGRADE_AND_ROLLBACK.md | same | Ops | P1 |
| 15 | IDE install / upgrade / Platform connect / gallery | **PASS** (CI overlay+gallery) / **NOT RUN** (Electron UX) | Overlay matrix CI green; Marketplace absent; Open VSX **publish** not done | IDE CI + `node scripts/check-gallery.mjs` | AI-HUB-IDE docs/* | IDE | P2 unsigned; P3 OVSX publish |
| 16 | License / SBOM / provenance / signature | **PASS** (inventory+SBOM+notices) / **BLOCKED** (stable signed IDE) | Extension CycloneDX; Platform release SBOM/Trivy path; IDE Ed25519 verify tests; no `UPDATE_SIGNING_KEY_PEM` | IDE `generate-extension-sbom.mjs`; `npm run test:update` | ThirdPartyNotices; channels/* | Compliance | P1 stable signing |

\*App-layer isolation **PASS**; Postgres RLS NULL-bypass remains **P0** on shared multi-hub DB — see SF-01.

---

## Evidence snapshot (this session)

| Check | Result |
|-------|--------|
| Platform `ruff check apps packages` | All checks passed |
| Platform `pytest -q` | 291 passed, 2 skipped |
| `scripts/check_architecture.py` | architecture OK |
| Gate subset pytest | 90 passed, 1 skipped |
| `docker compose … config` | EXIT 0 |
| `pytest -m libreoffice` | 1 skipped |
| IDE gallery + patch surface | OK |
| IDE update/channel tests | 9 passed |
| IDE extension tests | 26 passed |
| IDE CI / Overlay build | [CI](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50372083541) · [Overlay](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50372083598) success |
| Platform recent CI | success on `5bcda4b` docs push (prior) |

---

## Companion documents

| Doc | Purpose |
|-----|---------|
| [SECURITY_FINDINGS.md](SECURITY_FINDINGS.md) | Findings + risk acceptance |
| [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) | Honest product limits |
| [OPERATIONS_HANDOVER.md](OPERATIONS_HANDOVER.md) | Operator runbook index for RC |
| [COMPATIBILITY_MATRIX.md](COMPATIBILITY_MATRIX.md) | Platform ↔ clients ↔ IDE |

Earlier narrative acceptance: [docs/engineering/FINAL_ACCEPTANCE.md](../engineering/FINAL_ACCEPTANCE.md) (E2E theater scorecard) — still valid as historical; **this RC report is authoritative for Prompt 15**.
