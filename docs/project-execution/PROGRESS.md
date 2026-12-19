# Execution progress

**English** | [Русский](PROGRESS.ru.md)

Program: AI-HUB + AI-HUB IDE commercial readiness. Status vocabulary: `NOT STARTED`, `IN PROGRESS`, `DONE`, `BLOCKED`.

Audited product HEADs before this documentation iteration:

| Repo | SHA |
|------|-----|
| AI-HUB | `37fd50f38e98b45c66c237556fa716f50d70524e` |
| AI-HUB-IDE | `d760f6f6b1e76a6f369519453417dde1d5849976` |

## Stage tracker

| Stage | Status | Commit SHA | Push URL | Workflow run | Tests | Blockers |
|-------|--------|------------|----------|--------------|-------|----------|
| 00_MASTER_RULES | DONE | n/a (contract only) | n/a | n/a | n/a | none |
| 01_AUDIT_BASELINE | DONE | `56cc29290baa49208ec3613b15c9ab6a443fd512` | https://github.com/Ruvik1001/AI-HUB/commit/56cc29290baa49208ec3613b15c9ab6a443fd512 | CI [50420541602](https://github.com/Ruvik1001/AI-HUB/actions/runs/50420541602) success | local baseline in BASELINE.md; Hub CI green on docs SHA | Docker engine down on audit PC; GH Packages list 403 |
| 02_MONOREPO_SERVICE_ARCHITECTURE | DONE | `a0e82a4d499e7832aff87edf0d11dc8832d5267f` (feature `5804f58`) | https://github.com/Ruvik1001/AI-HUB/commit/a0e82a4d499e7832aff87edf0d11dc8832d5267f | CI [50423669993](https://github.com/Ruvik1001/AI-HUB/actions/runs/50423669993) success | `test_service_isolation_prompt02` + Hub CI green | Live MCP kill / two-replica LINK_CODES drills NOT RUN (Docker engine) |
| 03_BACKEND_PRODUCTION_HARDENING | DONE | `57478e2` (03a–03c) | https://github.com/Ruvik1001/AI-HUB/commit/57478e2c9f190e334e45f01e05ac549555ae6347 | 03c [50426030115](https://github.com/Ruvik1001/AI-HUB/actions/runs/50426030115) success | auth RLS, readyz, ARQ live, acceptance | NOT READY FOR PRODUCTION; full restore/load/chaos open |
| 04_IDE_BRANDING_PRODUCTIZATION | DONE | IDE `088602d37b1b2a7949ff01270c9f60eca201f4a0` | https://github.com/Ruvik1001/AI-HUB-IDE/commit/088602d37b1b2a7949ff01270c9f60eca201f4a0 | IDE CI [50504223679](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50504223679) success; Overlay [50504223731](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50504223731) success | overlay grep clean; Chat/onboarding → `aihub.openChat` | Stable unclaimed; clean VM NOT RUN |
| 05_VSCODE_EXTENSION_PRODUCTIZATION | DONE | IDE `5c6f791a1c7887f3595a142df62c80893a5750b9` | https://github.com/Ruvik1001/AI-HUB-IDE/commit/5c6f791a1c7887f3595a142df62c80893a5750b9 | IDE CI [50471095923](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50471095923) success; Overlay [50471095927](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50471095927) success | typecheck; 52 tests; VSIX verify; isolated VS Code install/activation | npm audit 7 moderate; CLI VSIX into rebuilt IDE FAIL |
| 06_RELEASE_AUTOMATION_AND_PUBLISHING | DONE | Hub `93c59bd85643b37846be5a38676b8fb687e816f3`; IDE `c2e78995fcce6be2fdd0743e3f75df26f18a410f` | https://github.com/Ruvik1001/AI-HUB/commit/93c59bd85643b37846be5a38676b8fb687e816f3 | Hub Release [50506496586](https://github.com/Ruvik1001/AI-HUB/actions/runs/50506496586) success; IDE Release [50507295213](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50507295213) success | Trivy CRITICAL 0; GHCR digest pull-back; IDE signed preview | Stable refused; Open VSX unpublished; Cosign UNVERIFIED |
| 07_LOCAL_ARTIFACTS_PACKAGE | DONE | IDE installer `8de682d955c9590262d0ce6347137c5b6495c72f` | https://github.com/Ruvik1001/AI-HUB-IDE/commit/8de682d955c9590262d0ce6347137c5b6495c72f | IDE CI [50491762838](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50491762838); installer [50491897645](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50491897645) success | VSIX + unsigned Setup EXE in `artifacts/`; isolated install/launch/upgrade/uninstall | platform unclaimed; clean VM NOT RUN; Copilot copy remains |
| 08_DEPLOYMENT_KIT_AND_SERVER_READINESS | DONE | Hub `9b51956ef66ec43764e267f67cb78ae099245254` | https://github.com/Ruvik1001/AI-HUB/commit/9b51956ef66ec43764e267f67cb78ae099245254 | CI [50479683689](https://github.com/Ruvik1001/AI-HUB/actions/runs/50479683689) success | compose `/readyz` smoke PASS in CI; secret-free kit copied | local Compose smoke NOT RUN (Docker Hub pull hang); no server session |
| 09_PC_HANDOFF_DEPLOY_AND_TEST | BLOCKED | | | | | access rotation and non-root SSH required; leaked root password unused |

## Prompt 01 evidence (pre-commit)

Local:

- Hub: version/ruff/architecture/docs_ru/contract/license OK
- Hub pytest: 574 passed, 3 skipped, 14 deselected
- Factory extension: 30 passed
- Local AI subset: 51 passed
- IDE extension: 52 passed
- IDE update tests: 21 passed

Remote on audited SHAs (before docs commit):

- AI-HUB CI [50415007468](https://github.com/Ruvik1001/AI-HUB/actions/runs/50415007468) success on `37fd50f`
- AI-HUB-IDE CI [50415706741](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50415706741) success on `d760f6f`
- AI-HUB-IDE Overlay [50415706621](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50415706621) success on `d760f6f`

Prompt 01 documentation commit:

| Repo | SHA | Push | Workflow |
|------|-----|------|----------|
| AI-HUB | `56cc29290baa49208ec3613b15c9ab6a443fd512` | https://github.com/Ruvik1001/AI-HUB/commit/56cc29290baa49208ec3613b15c9ab6a443fd512 | CI [50420541602](https://github.com/Ruvik1001/AI-HUB/actions/runs/50420541602) **success** on `56cc292` |
| AI-HUB-IDE | `1cc462907f3ff7524ff938bd3c7fbd84a633c414` | https://github.com/Ruvik1001/AI-HUB-IDE/commit/1cc462907f3ff7524ff938bd3c7fbd84a633c414 | CI [50420547769](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50420547769) **success**; Overlay [50420547702](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50420547702) **success** on `1cc4629` |

A follow-up docs commit that only records these IDs will have its own SHA; verify that SHA separately if this file is updated again.

## Prompt 02 evidence

Feature commit `5804f58` (MCP gateway, worker package fail-closed, inbox/heartbeat, LINK_CODES Redis, catalog/Compose). CI on that SHA failed (`test_webhook_idempotent_task` — handlers no longer soft-imported from worker module load). Fix commit `a0e82a4` registers integrations handlers in webhook intake.

| Item | Value |
|------|-------|
| AI-HUB HEAD (verified green) | `a0e82a4d499e7832aff87edf0d11dc8832d5267f` |
| Push | https://github.com/Ruvik1001/AI-HUB/commit/a0e82a4d499e7832aff87edf0d11dc8832d5267f |
| Workflow | CI [50423669993](https://github.com/Ruvik1001/AI-HUB/actions/runs/50423669993) **success** (python, compose, web, vscode-extension, local-ai, local-ai-windows, container-scan, gates) |
| Deployable processes | API, mcp-gateway, worker (role-scoped), bot, web, migrate, local-runtime — see [SERVICE_CATALOG.md](SERVICE_CATALOG.md) |
| VERIFIED | architecture import gates; remote MCP unreachable → API stays up (unit); worker role package fail-closed; inbox on execute; Compose wiring in CI |
| IMPLEMENTED_NOT_VERIFIED / NOT RUN | live MCP process kill/OOM drill; multi-replica LINK_CODES; measured throughput |

## Prompt 03 evidence

| Iter | SHA | Workflow | Notes |
|------|-----|----------|-------|
| 03a | `07dae91a62938f6fb7a3046b770e4632ba440deb` | [50424909999](https://github.com/Ruvik1001/AI-HUB/actions/runs/50424909999) success | Auth RLS + `test_auth_rls_postgres` |
| 03b | `3c6aafc1580dd6ed85034179e5e7dd7413d8c201` | [50425440636](https://github.com/Ruvik1001/AI-HUB/actions/runs/50425440636) success | Production readyz; restore drill alembic `0010_job_envelope` |
| 03c | `57478e2c9f190e334e45f01e05ac549555ae6347` | [50426030115](https://github.com/Ruvik1001/AI-HUB/actions/runs/50426030115) success | Live ARQ + [BACKEND_PRODUCTION_ACCEPTANCE.md](BACKEND_PRODUCTION_ACCEPTANCE.md) |

Acceptance verdict: **NOT READY FOR PRODUCTION** — see acceptance doc.

## Honest program status vs master completion criteria

| Criterion | Status |
|-----------|--------|
| Hub service boundaries and independent processes | PARTIAL (catalog + mcp-gateway + role workers VERIFIED in CI; Memory/Notify still packages) |
| Critical failure isolation | PARTIAL (remote MCP + worker fail-closed + production readyz VERIFIED; live kill/OOM drills NOT RUN) |
| API contracts and data ownership documented | PARTIAL |
| Required tests and CI gates green | PARTIAL (Prompt 03 CI green; chaos/load/E2E still missing) |
| IDE branded, installable, updatable, uninstallable | PARTIAL (unsigned Windows installer built; isolated install/launch/upgrade/uninstall PASS; platform unclaimed; Copilot copy remains) |
| Extension VSIX installs and works with IDE/Backend | PARTIAL (VS Code host smoke PASS; CLI VSIX into rebuilt IDE FAIL because bundled extension is treated as built-in) |
| Releases published or blockers named | PARTIAL (Hub `v0.3.1-pilot` and IDE `ide-v0.2.2-preview+oss.1.151.0` published; Stable refused; server deploy BLOCKED) |
| `.vsix` and IDE installer in `AI-HUB-COMPONENTS/artifacts/` | DONE (files present, checksums recorded; installer unclaimed) |
| Deployment kit verified on staging | PARTIAL (kit committed; CI compose `/readyz` PASS; staging and local Compose smoke NOT RUN) |
| Full EN/RU documentation set | PARTIAL |
| Final report with SHA, run IDs, evidence, limitations | PARTIAL (06–08 evidence recorded; Prompt 09 not started) |

## Prompt 06 evidence

Independent versions: Backend `0.2.0-pilot`, IDE `0.1.0-preview`, Extension `0.5.4`, Local Runtime `0.1.0`, bundle schema `1`, Code-OSS pin `1.151.0`, Alembic head `0010_job_envelope`. Contract: `docs/contracts/HUB_IDE_CONTRACT.json`.

| Item | Value |
|------|-------|
| Hub docs SHA | `55ce7c3a2e7d8b0985dbb649e854344f3c26dd42` |
| Hub CI | [50475468158](https://github.com/Ruvik1001/AI-HUB/actions/runs/50475468158) **success** |
| Hub Release | [50475024069](https://github.com/Ruvik1001/AI-HUB/actions/runs/50475024069) **failure** — fail-closed Trivy CRITICAL on Debian 12 (`zlib1g` CVE-2023-45853 `will_not_fix`, plus ffmpeg/mbedtls/sqlite/libxml2/glib) |
| Hub GitHub Releases | empty |
| IDE preview SHA | `6b0313e788c31709270826b683cfc6559f3cf8ff` |
| IDE preview | https://github.com/Ruvik1001/AI-HUB-IDE/releases/tag/ide-v0.1.0-preview+oss.1.151.0 (do not overwrite) |
| Signing / environments | secrets `0` / environments `0` on both repos |
| Stable / Open VSX | refused / unpublished |

Next Hub image step is a base-distro rebase. The scan gate was not weakened.

## Prompt 07 evidence

Local path: `D:\Project\AI-HUB-COMPONENTS\artifacts`. Binaries are not in Git.

| Artifact | Bytes | SHA-256 |
|----------|-------|---------|
| `VSCode-Extension/0.5.4/ai-hub-0.5.4.vsix` | 93273 | `a2c4a3a1c00996b0054151525f92a0744ef1e8b97f3b2002d6f65a1998d76e12` |
| `AI-HUB-IDE/0.1.0-preview/windows-x64/VSCodeSetup.exe` | 238346903 | `dcbda1a246f423ace6b680429bec269d6daf715b076d5c43e73abdb00fd5eef7` |

Installer source: IDE `8de682d955c9590262d0ce6347137c5b6495c72f`, CI [50491762838](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50491762838) success, Overlay [50491762855](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50491762855) success, Electron installer [50491897645](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50491897645) success. Unsigned. `desktop_installers.claimed=[]`.

Isolated smoke on this PC, install dir `%TEMP%\aihub-ide-smoke-7\install`: silent install PASS; CLI `1.151.0` / `b0a88f1ae0e77a6c2f8c67a67ff4f514ab307a97` / `x64`; GUI branded `AI-HUB IDE`; bundled `ai-hub.ai-hub` `0.5.4` activated; silent upgrade PASS; uninstall PASS; user-data marker kept. Clean VM NOT RUN. CLI VSIX install into the rebuilt IDE FAIL. Copilot/VS Code onboarding copy remains. Upgrade inside the Cursor workspace failed because `Cursor.exe` locked `node_modules.asar`.

## Prompt 08 evidence

Hub SHA `9b51956ef66ec43764e267f67cb78ae099245254`, CI [50479683689](https://github.com/Ruvik1001/AI-HUB/actions/runs/50479683689) **success**, including disposable production `/readyz` smoke. Production `/readyz` still requires worker heartbeat. Secret-free kit copied to `artifacts/deployment-kit`. Local Compose smoke on this PC NOT RUN after a hung Docker Hub pull. No server connection, no credentials requested, Prompt 09 not started.

Later credentials/permissions: target host access, deploy account, registry pull, DNS/TLS, backup escrow. Not requested in this iteration.

A follow-up docs commit that records these IDs must be verified on its own SHA.

## Production surfaces iteration

Independent versions: Backend `0.3.0-pilot`, IDE `0.2.0-preview`, Extension `0.6.0`, Local Runtime `0.1.0`, bundle schema `1`, Code-OSS pin `1.151.0`, Alembic head `0011_user_providers`.

| Item | Value |
|------|-------|
| Hub feature SHA | `0f9c0c2c3b4ec2ced1c3322abf3b33a770316ba1` |
| Hub CI | [50504223763](https://github.com/Ruvik1001/AI-HUB/actions/runs/50504223763) **success** |
| IDE feature SHA | `088602d37b1b2a7949ff01270c9f60eca201f4a0` |
| IDE CI / Overlay | [50504223679](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50504223679) / [50504223731](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50504223731) **success**; overlay grep clean |
| Local Hub pytest | 604 passed, 21 skipped |
| Local web UI | Models BYO + paired-node empty state; Chat `node: hub` + mock reply; Tasks Wait/Monitor |
| Runtime images | Trixie rebase; local Trivy CRITICAL 0 on worker and voice-off API; GHCR republish waits for `v0.3.0-pilot` |
| Prompt translation | opt-in, fail open; sample RU estimates did not show savings, so default stays off; live local-model measurement NOT RUN |
| Signing | self-signed secrets stored in GitHub; Stable still refused without claimed installers and clean VM smoke |
| Dedicated server | BLOCKED until password rotation, password login disabled, and non-root deploy key; leaked password unused |
| Published IDE preview | `ide-v0.1.0-preview+oss.1.151.0` must not be overwritten |

This docs commit records those IDs and must be verified on its own SHA.

## Preview release close-out

| Item | Value |
|------|-------|
| Hub tag / release | `v0.3.0-pilot` on `93c59bd85643b37846be5a38676b8fb687e816f3`; [Release 50506496586](https://github.com/Ruvik1001/AI-HUB/actions/runs/50506496586) **success**; https://github.com/Ruvik1001/AI-HUB/releases/tag/v0.3.0-pilot |
| Hub CI on release SHA | [50505997779](https://github.com/Ruvik1001/AI-HUB/actions/runs/50505997779) **success** |
| GHCR digests | api `sha256:e8181009e82218c1880d7dab6ef33cadd53d6836bea75cec360366dfa621c731`; worker `sha256:67d3ff7fdcf32932c4470e1175b4e49350d4f2c25a2730835c8b771c08dd49a5`; migrate `sha256:5f47c3bd3e284352825b674a1b460e21eebde9feb8900e07a8e04ca8ce980a79`; mcp-gateway `sha256:370e1300673256a5d9cefd88972feb1bd53f1cfc66feaad5d31fa903d64de37d` |
| Trivy | fail-closed CRITICAL scan on pulled `aihub-api:rc` and `aihub-worker:rc` (Debian 13.8) reported 0; gate not weakened |
| Catalog load/chat | live loopback: `catalog/fixture-tiny` load/chat/unload PASS; pytest 607 passed, 21 skipped |
| IDE tag / release | `ide-v0.2.1-preview+oss.1.151.0` on `c2e78995fcce6be2fdd0743e3f75df26f18a410f`; [Release 50507295213](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50507295213) **success**; signed `release.json`; checksum re-download OK |
| Preserved IDE tags | `ide-v0.1.0-preview+oss.1.151.0` and `ide-v0.2.0-preview+oss.1.151.0` were not moved. The 0.2.0 GitHub Release exists; its workflow failed post-publish checksum verify because signing ran after `SHA256SUMS.txt`. It was not overwritten. |
| Signing | self-signed update key signed the 0.2.1 preview manifest; Stable still refused; Cosign UNVERIFIED; desktop installers unclaimed |
| Dedicated server | BLOCKED until password rotation, password login disabled, and non-root deploy key; leaked password unused; no server session |

This docs commit records those IDs and must be verified on its own SHA.

## Preview 0.3.1-pilot / 0.2.2-preview

Independent versions: Backend `0.3.1-pilot`, IDE `0.2.2-preview`, Extension `0.6.0`, Local Runtime `0.1.0`, bundle schema `1`, Code-OSS pin `1.151.0`, Alembic head `0011_user_providers`.

| Item | Value |
|------|-------|
| Hub tag / release | `v0.3.1-pilot` on `1243de74d692b1f1709bf2de11e95d7b3553b5fa`; [Release 50520006041](https://github.com/Ruvik1001/AI-HUB/actions/runs/50520006041) **success**; https://github.com/Ruvik1001/AI-HUB/releases/tag/v0.3.1-pilot |
| Hub CI on release SHA | [50519543273](https://github.com/Ruvik1001/AI-HUB/actions/runs/50519543273) **success** |
| GHCR digests | api `sha256:bed4886ea70fc99b2ce61f732e27b18e21df4686b59755c41c81212f1e430523`; worker `sha256:8d255ff2a54c3b39d2bfbf7359bbc189d141454a0119a1e95ae77c9ffcc63786`; migrate `sha256:f5c47fde01b88e634f78c954c7e50751bb8c7ce04e6247bc56c030c86ef5ac52`; mcp-gateway `sha256:588b700214809e76e9b8b73b33f630a9cf5c8521afa038f93e5a892a7008e15d` |
| Trivy | fail-closed CRITICAL scan after digest pull-back; gate not weakened |
| IDE tag / release | `ide-v0.2.2-preview+oss.1.151.0` on `0cce89e5e5dda5a820c7e60f407430a4b3f95546`; [Release 50520007928](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50520007928) **success**; signed `release.json`; checksum re-download OK |
| IDE CI / Overlay | [50519541969](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50519541969) / [50519541952](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50519541952) **success** |
| Preserved tags | `v0.3.0-pilot`, `ide-v0.1.0-preview+oss.1.151.0`, `ide-v0.2.0-preview+oss.1.151.0`, and `ide-v0.2.1-preview+oss.1.151.0` were not moved |
| Signing | self-signed update key signed the 0.2.2 preview manifest; Stable still refused; Cosign UNVERIFIED; desktop installers unclaimed |
| Dedicated server | BLOCKED until password rotation, password login disabled, and non-root deploy key; leaked password unused; no server session |

This docs commit records those IDs and must be verified on its own SHA.
