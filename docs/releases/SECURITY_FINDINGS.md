# Security findings — RC 2026-12-18

Sources: live pytest this session, [RISK_REGISTER.md](../audit/RISK_REGISTER.md), IDE gallery/signing checks. Severity: **Critical / High / Medium / Low**.

## Summary

| ID | Severity | Status | Release impact |
|----|----------|--------|----------------|
| SF-01 | High (Critical on shared multi-hub PG) | **Closed (code)** — residual misconfig only | Shared multi-tenant remains **unsupported**; dedicated path hardened |
| SF-02 | Medium | Accepted (limited beta) | Document topology; no host STDIO in prod |
| SF-03 | Medium | Open (tooling ready; live drill NOT RUN) | Blocks production durability SLA until restore PASS |
| SF-04 | Medium | Accepted | IDE stable signing absent — preview only |
| SF-05 | Low | Accepted | Open VSX extension not published |
| SF-06 | Low | Accepted | LibreOffice visual QA not in default CI |
| SF-07 | Medium | Mitigated in code | SSRF/rebind residual at edge — keep egress ACL |
| SF-08 | Low | Accepted | Load/chaos NOT RUN |

Prompt **02** (2026-12-18): SF-01 closed in code for dedicated topology. Shared multi-tenant DB stays unsupported (`HUB_MODE=shared` refused without lab override). No open **P0 data-isolation** finding for the supported path.

---

## SF-01 — Postgres RLS fail-open when `app.hub_id` unset

| Field | Value |
|-------|--------|
| Severity | **High** (was Critical on shared PG) — **Closed in code** (`0008`/`0009`, `aihub_app`, preflight, dedicated default) |
| Evidence | Fail-closed policy; API/worker `set_hub_rls`; production role preflight; `tests/test_rls_postgres.py` in CI; `scripts/diagnose_db_tenancy.py` |
| Residual | Mis-pointing runtime at superuser `aihub` still bypasses RLS — preflight refuses in production profile |
| Owner | Platform data / security |
| Deadline | n/a (closed for supported topology) |
| Risk acceptance | Shared multi-tenant **unsupported** until adversarial gates (separate) |

## SF-02 — STDIO MCP host execution

| Field | Value |
|-------|--------|
| Severity | Medium (High if operators disable sandbox) |
| Evidence | Production profile fail-closed to container sandbox (`docs/security/MCP_STDIO_SANDBOX.md`); unit tests PASS |
| Mitigation | Do not set trusted-host overrides in production; pin sandbox image; no docker.sock mounts for hub API |
| Owner | MCP / Ops |
| Deadline | Continuous |
| Risk acceptance | **Accepted** with deploy checklist |

## SF-03 — Backup/restore not drilled on target topology

| Field | Value |
|-------|--------|
| Severity | Medium (policy: **blocks production durability SLA**) |
| Evidence | Prompt 03: encrypted manifest v2, retention protect-last, restore guards, CI drill harness; **live drill NOT RUN** on audit host (`RESTORE_DRILL_EVIDENCE.md`) |
| Mitigation | Green CI `compose` restore_drill or staging PASS before durability claims |
| Owner | Ops |
| Deadline | Before internal production |
| Risk acceptance | **Accepted for limited beta** (no durability SLA); **not** production-ready backup |

## SF-04 — IDE update signing / Electron code signing

| Field | Value |
|-------|--------|
| Severity | Medium |
| Evidence | Ed25519 verify tests PASS; `UPDATE_SIGNING_KEY_PEM` absent → unsigned-preview only; Electron installer **not claimed** |
| Mitigation | Ship overlay preview; forbid `stable` channel without key; no trademark misuse (disclaimer in product.json) |
| Owner | IDE |
| Deadline | Before advertising stable IDE binaries |
| Risk acceptance | **Accepted for limited beta** |

## SF-05 — AI-HUB extension not on Open VSX

| Field | Value |
|-------|--------|
| Severity | Low |
| Evidence | Publishing doc gated on PAT; gallery points at Open VSX; Marketplace endpoints absent (`check-gallery` OK) |
| Mitigation | Bundle first-party extension in IDE; allowlist-only |
| Owner | IDE |
| Deadline | When publisher identity ready |
| Risk acceptance | **Accepted** |

## SF-06 — Visual QA without LibreOffice in CI

| Field | Value |
|-------|--------|
| Severity | Low |
| Evidence | `pytest -m libreoffice` → skipped |
| Mitigation | Structural OOXML QA in default suite; do not claim pixel-perfect GA |
| Owner | Artifacts |
| Deadline | Optional staging job |
| Risk acceptance | **Accepted** |

## SF-07 — Outbound SSRF residual

| Field | Value |
|-------|--------|
| Severity | Medium residual |
| Evidence | Pin-IP transport + policy tests PASS; edge ACL still recommended |
| Mitigation | Egress firewall per OUTBOUND_NETWORK_POLICY.md |
| Owner | Security / Ops |
| Risk acceptance | **Accepted** with network controls |

## SF-08 — Load and process-kill chaos

| Field | Value |
|-------|--------|
| Severity | Low–Medium |
| Evidence | Unit recovery PASS; compose worker-kill / load smoke **NOT RUN** |
| Mitigation | No capacity claims; single-node beta only |
| Owner | SRE |
| Risk acceptance | **Accepted for limited beta** |

---

## Blocker policy check

| Policy item | Verdict |
|-------------|---------|
| Critical/High exploitable authz or sandbox issue | No demonstrated Critical in suite; SF-01 High conditional |
| Cross-tenant/project data leak | App tests PASS; SF-01 residual at DB layer |
| Secrets exposure | No new finding this RC; SecretStorage + redaction paths present |
| Production STDIO without isolation | Fail-closed by default — do not disable |
| Unbounded production auto-remediation | Ops path requires approval ceilings — no change this RC |
| Lost/duplicated non-idempotent job side effects | Unit coverage PASS; chaos NOT RUN |
| Unverified backup/restore | **Open** — blocks internal prod |
| Untrusted update/extension source | Marketplace banned; unsigned IDE preview explicit |
| Unlicensed / trademark misuse | Notices + branding disclaimer present |
| Missing rollback/incident procedures | Docs present; rehearsal NOT RUN |

**Bottom line:** limited beta OK with SF-01 topology constraint; **not** internal production until SF-01 (if shared PG), SF-03, and staging digest gates close.
