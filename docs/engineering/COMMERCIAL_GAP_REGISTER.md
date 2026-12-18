# Commercial gap register

Single backlog for Platform + IDE commercial readiness. Owners are role labels (not individuals).  
**Acceptance** must cite evidence level: code / unit / CI / staging / production.

Baseline: Platform `e2229db` · IDE `b2494fc` · Date 2026-12-18.

| ID | Sev | Repo | Finding | Evidence | Scenario | Fix direction | Tests required | Deps | Fixed? |
|----|-----|------|---------|----------|----------|---------------|----------------|------|--------|
| G-01 | P0 | Platform | Shared-DB multi-tenant without proving `aihub_app` + GUC everywhere in ops | CI RLS suite; preflight; dedicated default; shared refused | Cross-hub read if superuser/`BYPASSRLS` used in prod | Done for **supported** dedicated path; shared remains unsupported | CI `test_rls_postgres` + diagnose script | Prompt 02 | **Fixed (dedicated)** — shared still unsupported |
| G-02 | P0 | Platform | Ops incidents now upsert to PG + durable delivery fingerprint; hot cache still used | `store.py` wired from API; hydrate open incidents | Multi-process chaos / live Sentry still unproven | Staging chaos + live alert smoke | Persist unit PASS; multi-proc/live **NOT RUN** | Prompt 12 | **Partial** |
| G-03 | P0 | Platform | Backup restore proves connectivity not business data / object storage | Prompt 03 harness + seed marker; live **NOT RUN** | Silent data loss / orphan files | CI/staging PASS evidence required | restore_drill + post_restore_verify | Prompt 03 | **Partial** (tooling; evidence NOT RUN) |
| G-04 | P1 | Platform | Coding agent: fixture sandbox+pytest gate+draft PR shipped; live GH clone/LLM codegen not GA | `coding_agent/` + fixture; `tests_run` required | Operators over-read as full AI coder | Wire disposable GH repo + optional LLM; keep no auto-merge | Unit+fixture PASS; live GH **NOT RUN** | Prompt 07 | **Partial** (fixture E2E PASS; live/LLM NOT RUN) |
| G-05 | P1 | Platform | `echo` still default for non-GitHub intake + chat multitask | `task_intake.py`, `chat.py` | Fake task completion theater | Real handlers or refuse create unknown work | Negative: unknown handler → FAIL | Prompt 06/07/14 | **Open** |
| G-06 | P1 | Platform | Workstation shell RCE / env leak | typed `local_exec` + scrubbed env; production denies freeform | Residual: trusted-shell opt-in in dev | Keep production default; Hub PendingApproval wiring still partial (R-19) | Extension + bridge unit tests PASS | Prompt 05 | **Partial** |
| G-07 | P1 | Platform | Durable jobs: envelope/SM/lease/fence/outbox/inbox/DLQ replay/UI done; live ARQ kill/restart still not drilled in CI | Unit + optional `pytest.mark.postgres` lease; `AIHUB_SKIP_ARQ` in default CI | Lost jobs under Redis blip if outbox not drained | Compose Redis kill mid-handler + restore | Staging drill still required | Prompt 06 | **Partial** (code PASS; live broker drill NOT RUN) |
| G-08 | P1 | Platform | MCP production contour: session pool + HTTP ref server unit PASS; live container sandbox E2E **NOT RUN** | unit + HTTP ref + chat loop | Ops may over-read beta as GA | Keep `ga_claim:false`; dind/staging E2E required for GA | Container + ref servers in CI/staging | Prompt 04 | **Partial** |
| G-09 | P1 | Platform | LLM contracts/routing/budgets/evals shipped; live multi-provider tool matrix still opt-in | Contract+SSRF+budget+eval unit PASS; `live_llm` NOT RUN in public CI | Over-read mock evals as quality SLOs | Keep `marketing_claim_allowed:false`; optional secrets job | Contract tests PASS; live **NOT RUN** | Prompt 09 | **Partial** |
| G-10 | P1 | Platform | Structural+honesty shipped; `visual_qa_ready` gated on LO; live LO CI often skip | `@pytest.mark.libreoffice` | Claiming client-ready without LO | Keep visual_check_not_performed; pin artifact image in CI | Golden PASS; LO job NOT RUN here | Prompt 08 | **Partial** |
| G-11 | P1 | Platform | Skills lifecycle/deps/evals/supply-chain shipped; live chat E2E that selection steers tools still NOT RUN | unit+CI selection/execution PASS; `/skills` admin; approve needs eval | Selection OK, execution wrong in chat | Chat E2E with skill tools | Eval gate in CI; live chat **NOT RUN** | Prompt 10 | **Partial** |
| G-12 | P1 | IDE | Electron branded binary build blocked | `BUILD_STATUS` success false | Cannot ship installers | Pin Node 22.20.0; fix native CI; only then claim | Overlay already; Electron job | Prompt 18 | **Open** |
| G-13 | P1 | IDE | Stable signing / notarization / Open VSX publish blocked | no credentials / PAT | Unsigned marked stable | Secrets in CI; publish preview first | Sign+verify tests exist | Prompt 20/22 | **Open** |
| G-14 | P2 | Platform | Deploy profiles + split-workers + migrate lock shipped; staging up/down/upgrade drill **NOT RUN** | Compose single-host/split-workers/external; Ansible upgrade.yml | Bad rollout / HA marketing | Run disposable staging drill; pin digests | Prompt 15 | Prompt 15 | **Partial** |
| G-15 | P2 | Both | IDE↔Platform E2E login→diff→cancel | SoT contract + matrix sync + diagnostics/gate unit PASS; live Compose/Electron scenarios 2–8 **NOT RUN** | Host UX breaks under real Hub | Run disposable Compose + `@vscode/test-electron` smoke for scenarios 1–9 | Prompt 21 | **Partial** |
| G-16 | P2 | Platform | Observability wired (metrics/logs/probes/SLO/load+chaos harness); prod scrape + chaos **NOT RUN** | `slo.py` insufficient_data until samples; harnesses ready | False 99.99 / PASS from NOT RUN | 14d scrape; execute chaos catalog | Prompt 13 baseline | Prompt 13 | **Partial** |
| G-19 | P2 | Platform | Web UX beta: setup wizard + truthful caps; full Playwright/a11y/OAuth Connect still open | Setup `/setup`; badges from capabilities; e2e scaffold | Fake ready / silent errors | Run Playwright against Compose; OAuth Connect UI; axe | Prompt 14 | Prompt 14 | **Partial** |
| G-20 | P2 | Platform | Supply-chain pipeline + VERSION/SBOM/license gates shipped; Cosign + live tag publish **NOT RUN** / UNVERIFIED | `release.yml` + `ci.yml` gates; `THIRD_PARTY_NOTICES`; check_version | Unsigned/unverified claim as signed GA | OIDC Cosign on publish; fill release report from artifacts | Prompt 16 | Prompt 16 | **Partial** |
| G-21 | P2 | Both | Public OSS promote / community contributions | Community docs+templates+dev_check+devcontainer PASS; live UI screenshots NOT RUN; Cosign/signed stable UNVERIFIED; trademark counsel UNVERIFIED | Over-claim GA or commercial SLA | Capture UI screenshots from tagged build; OIDC Cosign; counsel on marks | Prompt 22 | Prompt 22 | **Partial** |
| G-22 | P1 | Platform | Service isolation / horizontal scale incomplete | Role peek-claim + docs Stage A/B; MCP still in-API; load/chaos NOT RUN | Whole-platform outage on MCP hang; unmeasured 1000 VU | Stage C MCP process; Compose chaos; k6 1000 VU report | Prompt 24 | Prompt 24 | **Partial** |
| G-17 | P3 | Platform | Local-bridge was stub MCP banner | versioned FS protocol; `shell:false` `mcp:false` | — | Keep as FS bridge only | protocol/auth/fs tests | Prompt 05 | **Closed** |
| G-18 | P3 | IDE | macOS/ARM not claimed | platforms.json | Support pressure | After linux/win Electron green | — | later | **Open** |

## Backlog buckets

### P0 — security / data-loss blockers
G-01, G-02, G-03

### P1 — core product workflows
G-04 … G-13, G-22

### P2 — UX / operations
G-14 … G-16, G-19, G-20, G-21

### P3 — polish
G-17, G-18

## Acceptance template

For each gap closure PR: update this row `Fixed?=Yes` with SHA + evidence level; never mark Fixed on docs-only.
