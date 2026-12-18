# Commercial acceptance report — independent audit (Prompt 23)

| Field | Value |
|-------|--------|
| Auditor role | Independent release auditor (this session) |
| Date (UTC) | 2026-12-18 / 2026-12-19 |
| Method | Re-read gap/PROGRESS/security docs; verify against **fresh** commands on working trees; prior PROGRESS text is **not** treated as proof |
| Hub git HEAD (committed) | `e2229db2011962221af2b4d2008c9e59f0c368c7` |
| Hub working tree | **Dirty** — large uncommitted Prompt 00–22 surface (acceptance applies to **this working tree**, not a clean tag) |
| IDE git HEAD (committed) | `b2494fcb705dc02a7a1ba33a8b2f1aa479f5d8d3` |
| IDE working tree | **Dirty** |
| Product `VERSION` | `0.2.0-pilot` |
| Extension (IDE tree) | `0.5.4` |
| Host pin | Code-OSS `1.151.0` / SHA `b0a88f1ae0e77a6c2f8c67a67ff4f514ab307a97` |
| Companion IDE report | [AI-HUB-IDE `docs/releases/COMMERCIAL_ACCEPTANCE_REPORT.md`](../../../AI-HUB-IDE/docs/releases/COMMERCIAL_ACCEPTANCE_REPORT.md) |

---

## Hard recommendation (do not soften)

### Hub (Platform)

| Target segment | Status |
|----------------|--------|
| Public / community limited beta (dedicated single-hub, honest feature matrix) | **`READY FOR LIMITED BETA`** |
| Internal production | **`NOT READY`** |
| Single-tenant production | **`NOT READY`** |
| Multi-tenant production | **`NOT READY`** |

**Go/No-Go:** **GO only for limited beta** under dedicated Postgres, `HUB_MODE=dedicated`, `AIHUB_AUTO_MIGRATE=0`, no durability/uptime/SLA claims, no MCP/artifact/coding-agent GA claims.  
**NO-GO** for any production tier until P0 restore drill + live Compose upgrade/rollback evidence exist and open P1 theater (`echo` multitask — G-05) is closed or refused.

### IDE (separate)

| Target segment | Status |
|----------------|--------|
| IDE Stable distribution | **`NOT READY`** (`READY FOR IDE STABLE DISTRIBUTION` denied) |
| Extension / overlay preview for Hub pilot | Acceptable as **preview** only — not a Stable product |

Signed installers on every claimed platform: **absent** (`desktop_installers.claimed` = `[]`). Electron build **FAIL** on audited host (MSB8040 Spectre).

---

## Environment / toolchain (this audit)

| Item | Observed |
|------|----------|
| OS | Windows 10 (win32 10.0.19045) |
| Hub Python | `.venv` (`uv`-managed); `LLM_MOCK=1`, `AIHUB_SKIP_ARQ=1` |
| Node | System + IDE extension toolchain; Electron attempt used Node 24.22.3 (prior evidence) |
| Docker | Binary present; **daemon not running** → Compose gates **NOT RUN** |
| PostgreSQL | No `DATABASE_URL` / `AIHUB_DATABASE_URL` → `@pytest.mark.postgres` **13 skipped** |
| LibreOffice | `soffice` not on PATH → visual QA **NOT RUN** |
| Live LLM keys | **Not used** (no real provider test this session) |
| Production credentials | **Not used** |

---

## Gate matrix (fresh evidence)

Legend: **PASS** / **FAIL** / **BLOCKED** / **NOT RUN**. Skip ≠ PASS.

| Gate | Result | Command / evidence | Notes |
|------|--------|-------------------|-------|
| Locked deps / VERSION authority | **PASS** | `.venv\Scripts\python scripts/check_version.py` → `0.2.0-pilot` / `0.2.0a0` | Dirty tree still consistent |
| License policy (venv dists) | **PASS** | `check_license_policy.py` → OK | System Python earlier false-positive on `swig` — ignore; venv authoritative |
| Docs EN/RU pairs | **PASS** | `check_docs_ru.py` → `docs_ru_ok` | |
| Hub↔IDE contract sync | **PASS** | `check_hub_ide_contract.py` + IDE `check-hub-ide-contract.mjs` | Pins `0.5.4` / `1.151.0` |
| Architecture import boundaries | **PASS** | `check_architecture.py` → OK | |
| Ruff lint | **FAIL** | `ruff check .` → **17 errors** (I001/F401/F841/E713) | Blocks clean CI tag until fixed |
| Unit/integration (default markers) | **PASS** | `pytest -q -m "not postgres and not libreoffice and not live_llm"` → **411 passed, 1 skipped, 15 deselected** (~191s) | |
| Adversarial unit subset | **PASS** | RLS policy, tenancy unit/leak, local-bridge, contract, backup crypto, ops persistence, MCP authz → **50 passed** | Not live adversarial |
| PostgreSQL RLS suite | **NOT RUN** | `-m postgres` → **13 skipped** (no DB URL) | Evidence needed: CI/staging Postgres green `test_rls_postgres` + diagnose script |
| MCP ref HTTP / session pool | **PASS** (unit) | Included in 411 | Live container sandbox E2E **NOT RUN** (G-08) |
| Local bridge / path / env / approval | **PASS** (unit) | `test_local_bridge_security` + extension security tests | Live host escape **NOT RUN** |
| Durable job restart/lease | **PARTIAL** | Unit in 411; `test_jobs_pg_lease` postgres skipped; live ARQ kill **NOT RUN** (G-07) | |
| Real GitHub draft PR (disposable repo) | **NOT RUN** | Fixture/mock path only (G-04) | Need disposable GH repo + token |
| Artifact render + LibreOffice visual QA | **NOT RUN** / structural in unit | `-m libreoffice` collect=1; no soffice | Structural OOXML covered in 411 |
| Real LLM provider | **NOT RUN** | `-m live_llm` collect=1; keys not configured | |
| Integration connector E2E (live OAuth) | **NOT RUN** | Mock/unit only (G-11 integrations) | |
| Incident lifecycle multi-process | **PARTIAL** | `test_ops_persistence` unit PASS; live chaos **NOT RUN** (G-02) | |
| Docker Compose clean install/migrate/upgrade/health/restart/rollback | **NOT RUN** | Docker daemon down (G-14) | |
| Backup → clean restore → smoke | **NOT RUN** | Scripts exist; live drill **NOT RUN** (G-03 / SF-03) | |
| Performance/load/chaos baseline | **NOT RUN** | Harnesses under `scripts/load`, `scripts/chaos` not executed (G-16) | |
| Secret scan (gitleaks) this session | **NOT RUN** | CI workflow defines it; not re-run locally | |
| SBOM / provenance / Cosign | **PARTIAL** / **UNVERIFIED** | Scripts/workflows exist; Cosign publish **NOT RUN** (G-20) | |
| Web lint | **PASS*** | `apps/web` `next lint` → warnings only (hooks/fonts) | *warnings ≠ errors |
| In-tree vscode-extension tests | **PASS** | `apps/vscode-extension` npm test → **30 passed** | |
| IDE extension tests | **PASS** | `extensions/ai-hub` npm test → **39 passed** | |
| IDE update/signing unit | **PASS** | `update-and-channels.test.mjs` → **21 passed** | Tamper/replay/downgrade unit only |
| IDE Electron installer / install/upgrade/uninstall | **FAIL** / **NOT RUN** | Prior `ELECTRON_INSTALLER_STATUS` success=false MSB8040; claimed=[] | |
| IDE signature / updater live | **NOT RUN** | No signing secrets; stable unsigned refused in unit | |
| Hub↔IDE live E2E scenarios 1–9 | **NOT RUN** / partial unit | Prompt 21 report; G-15 | |

---

## Contradictions / stale reports detected

| Finding | Severity | Action |
|---------|----------|--------|
| `KNOWN_LIMITATIONS.md` still allowed claim “Code-OSS **1.107.1**” while `UPSTREAM` / matrix = **1.151.0** | Medium (docs honesty) | **Corrected** in this audit to 1.151.0 + no desktop claim |
| `FINAL_ACCEPTANCE.md` suite snapshot (161 pytest) vs this tree **411** passed | Low | Superseded by this report; do not cite old counts |
| PROGRESS files claim DONE while many gates remain NOT RUN | Process | Acceptable if labeled; **this report overrides** for ship decision |
| Gap G-01 “Fixed (dedicated)” vs Postgres suite **skipped** here | Medium | Code+CI intended; **this host has no live RLS proof** — production still requires CI/staging green |
| Commercial “READY_FOR_LIMITED_BETA” (Prompt 15 RC) vs P0 G-02/G-03 still Partial | Accepted with conditions | Limited beta ≠ production; keep P0 open |

---

## Adversarial audit (safe / disposable only)

| Attempt | Result | Evidence |
|---------|--------|----------|
| Cross-tenant / RLS unset (live PG) | **NOT RUN** | No Postgres |
| RLS fail-closed SQL/policy unit | **PASS** | `test_rls_fail_closed_policy` + tenancy unit |
| Tenancy leak (app-layer) | **PASS** | `test_tenancy_leak` |
| MCP grant revoke / authz | **PASS** (unit) | `test_mcp_authz_grants` |
| SSRF / sandbox escape live | **NOT RUN** | Covered partially in default suite units historically; container escape **NOT RUN** |
| Token leakage / SecretStorage | **PASS** (unit patterns) | IDE/extension tests; no live token used |
| Update tampering/replay/downgrade | **PASS** (unit) | IDE 21 update tests |
| Archive traversal / path escape | **PASS** (unit) | `safe-extract` + local-bridge tests |
| Backup corruption live | **NOT RUN** | Crypto unit PASS only |

**No live attack against shared/production systems was performed.**

---

## Product journeys (walk)

| Journey | Result | Why |
|---------|--------|-----|
| Admin deploys Hub + configures provider | **NOT RUN** | Compose daemon down; no real provider keys |
| Developer IDE + project context + agent | **NOT RUN** live | Extension unit/wizard only; Electron host not installable |
| Professional DOCX/PPTX + visual QA | **NOT RUN** visual | No LibreOffice; structural path exists in unit suite |
| Issue → isolated workspace → tests → Draft PR | **NOT RUN** live GH | Fixture/mock only; `tests_run` not live |
| Ops 5xx → diagnose → approved runbook | **PARTIAL** | Unit/persistence; live alert path **NOT RUN** |
| Operator restore from backup + verify | **NOT RUN** | SF-03 / G-03 |

---

## Unresolved risk register

| ID | Sev | Risk | Owner | Blocks |
|----|-----|------|-------|--------|
| G-03 / SF-03 | P0 | Backup/restore not drilled on target topology | `@platform-ops` | Internal/single-tenant production |
| G-02 | P0 | Ops multi-process durability unproven | `@platform-ops` | Production incident SLA |
| G-01 residual | P0* | Shared multi-hub PG still unsupported; live RLS not proven on this host | `@platform-core` | Multi-tenant production (*dedicated path code exists) |
| G-05 | P1 | `echo` handler theater for multitask / non-GH intake | `@platform-jobs` | Honest agent workflows |
| G-04…G-11 | P1 | Live MCP/LLM/GH/artifact/skills E2E gaps | various | GA feature claims |
| G-12 / G-13 | P1 | Electron + signing blocked | `@ide-desktop` | IDE Stable |
| G-14…G-16, G-19…G-21 | P2 | Deploy/E2E/obs/OSS polish | various | Production polish |
| Lint debt | P2 | 17 ruff errors on working tree | `@platform-core` | Clean release tag / CI green |
| Dirty trees | P2 | Acceptance not on immutable tag | `@release` | Reproducible release report |

---

## Topology / platforms validated

| Item | Validated? |
|------|------------|
| Dedicated single-hub Compose (docs) | Documented; **runtime NOT RUN** this session |
| Shared multi-tenant | **Unsupported** — not validated for production |
| HA / multi-AZ | **Not implemented** |
| IDE OS/arch claimed installers | **None** (`claimed: []`) |
| Overlay linux/win | Policy claimed; Electron installers **not** |

### Rollback path (documented, not exercised)

Redeploy previous image digest; DB restore only with explicit confirm (`restore.sh`). **Rollback drill NOT RUN.**

---

## Capability honesty (must match API)

Statuses remain as [docs/features.md](../features.md) / `GET /api/v1/product/capabilities` — **beta** for MCP, artifacts, integrations, ops, VS Code; multi-tenant SaaS **absent**; Cosign **not claimed**.

---

## Exact commands (auditor session)

```text
# Hub
.\.venv\Scripts\python.exe scripts/check_version.py          # PASS
.\.venv\Scripts\python.exe scripts/check_license_policy.py   # PASS
.\.venv\Scripts\python.exe scripts/check_docs_ru.py           # PASS
.\.venv\Scripts\python.exe scripts/check_hub_ide_contract.py  # PASS
.\.venv\Scripts\python.exe scripts/check_architecture.py      # PASS
.\.venv\Scripts\python.exe -m ruff check .                   # FAIL (17)
$env:LLM_MOCK=1; $env:AIHUB_SKIP_ARQ=1
.\.venv\Scripts\python.exe -m pytest -q -m "not postgres and not libreoffice and not live_llm"
# → 411 passed, 1 skipped, 15 deselected
.\.venv\Scripts\python.exe -m pytest -q -m postgres          # 13 skipped (NOT RUN)
# IDE
cd extensions/ai-hub; npm test                               # 39 passed
node scripts/check-hub-ide-contract.mjs                      # PASS
node --test scripts/test/update-and-channels.test.mjs        # 21 passed
```

Artifacts: pytest stdout in auditor terminal; IDE `ELECTRON_INSTALLER_STATUS.md` (success=false); no Compose logs; no restore drill logs.

---

## Final principle

A commercial product is installable, supportable, secure, observable, and recoverable with **demonstrable** capabilities. This working tree shows a **strong automated unit/integration core** and **honest documentation**, but **does not** demonstrate live install, RLS-on-Postgres, backup restore, durable broker chaos, real providers, or shippable IDE binaries.

**Hub: READY FOR LIMITED BETA only. Production: NO-GO. IDE Stable: NO-GO.**

Russian: [COMMERCIAL_ACCEPTANCE_REPORT.ru.md](COMMERCIAL_ACCEPTANCE_REPORT.ru.md).
