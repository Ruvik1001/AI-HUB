# Security findings — RC 2026-12-18

Sources: live pytest this session, [RISK_REGISTER.md](../audit/RISK_REGISTER.md), IDE gallery/signing checks. Severity: **Critical / High / Medium / Low**.

## Summary

| ID | Severity | Status | Release impact |
|----|----------|--------|----------------|
| SF-01 | High (Critical on shared multi-hub PG) | Open | Blocks multi-tenant shared-DB production |
| SF-02 | Medium | Accepted (limited beta) | Document topology; no host STDIO in prod |
| SF-03 | Medium | Accepted | Backup/restore unverified — blocks internal prod |
| SF-04 | Medium | Accepted | IDE stable signing absent — preview only |
| SF-05 | Low | Accepted | Open VSX extension not published |
| SF-06 | Low | Accepted | LibreOffice visual QA not in default CI |
| SF-07 | Medium | Mitigated in code | SSRF/rebind residual at edge — keep egress ACL |
| SF-08 | Low | Accepted | Load/chaos NOT RUN |

No **Critical exploitable authz bypass** was demonstrated in the unit/integration suite this session. Cross-hub **app-layer** filters and MCP project grants have passing tests. The outstanding **P0 topology** issue is RLS fail-open (SF-01).

---

## SF-01 — Postgres RLS fail-open when `app.hub_id` unset

| Field | Value |
|-------|--------|
| Severity | **High**; **Critical** if multiple hubs share one Postgres |
| Evidence | Alembic `0002` policy allows NULL GUC; worker sessions may omit GUC ([RISK_REGISTER R-03](../audit/RISK_REGISTER.md)) |
| Tests | App tenancy: `tests/test_tenancy_leak.py` **PASS**; Postgres RLS on/off **NOT RUN** |
| Mitigation (beta) | **Dedicated database (or cluster) per hub**; never co-locate hubs on one PG without fail-closed RLS |
| Owner | Platform data / security |
| Deadline | Before multi-hub shared-DB or `READY_FOR_INTERNAL_PRODUCTION` |
| Risk acceptance | **Accepted for limited beta** under dedicated-DB constraint only |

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
| Severity | Medium (policy: **blocks production release**) |
| Evidence | `deploy/scripts/backup.sh`, `restore.sh`, `restore_drill.sh` present; **NOT RUN** this RC |
| Mitigation | Run restore drill on staging before any durability SLA |
| Owner | Ops |
| Deadline | Before internal production |
| Risk acceptance | **Accepted for limited beta** (no durability SLA) |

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
