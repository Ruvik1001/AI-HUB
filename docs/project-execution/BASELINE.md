# Baseline — Prompt 01 forensic audit

**English** | [Русский](BASELINE.ru.md)

Audit date: 2026-12-19 (UTC+3). Repos audited at the SHAs below. No product code was changed before this baseline was recorded.

This document records **facts**. Implementation status uses: `VERIFIED`, `IMPLEMENTED_NOT_VERIFIED`, `PARTIAL`, `BLOCKED`, `NOT_IMPLEMENTED`.

## 1. Repository identity

| Field | AI-HUB | AI-HUB-IDE |
|-------|--------|------------|
| Remote | https://github.com/Ruvik1001/AI-HUB | https://github.com/Ruvik1001/AI-HUB-IDE |
| Default branch | `main` | `main` |
| Local branch / upstream | `main` tracking `origin/main` | `main` tracking `origin/main` |
| HEAD SHA | `37fd50f38e98b45c66c237556fa716f50d70524e` | `d760f6f6b1e76a6f369519453417dde1d5849976` |
| HEAD date | 2026-12-19 03:02:38 +0300 | 2026-12-19 03:07:57 +0300 |
| HEAD subject | Allowlist security-eval fixtures for gitleaks and neutralize fake API key. | Add Russian sibling for Local AI Manager progress note. |
| Working tree at audit start | clean (`git status --porcelain` empty) | clean |
| Tags (local and `git ls-remote --tags`) | none | none |
| GitHub Releases | none (`gh release list` empty) | none |
| License (GitHub API) | MIT | Other / `NOASSERTION` (repo `LICENSE` is MIT; GitHub did not classify) |
| Visibility | public | public |
| Branch protection on `main` | not configured (`GET .../protection` → HTTP 404) | not configured (HTTP 404) |
| Authenticated `gh` account | `Ruvik1001`; repo permissions admin/push | same |
| GitHub Packages list | `BLOCKED` — token lacks `read:packages` (HTTP 403) | same |

Uncommitted files at audit start: none in either repo.

## 2. GitHub Actions on the audited SHAs

Runs were queried with `gh run view` for the exact `headSha`.

### AI-HUB `37fd50f38e98b45c66c237556fa716f50d70524e`

| Workflow | Run ID | Status | Conclusion |
|----------|--------|--------|------------|
| CI | [50415007468](https://github.com/Ruvik1001/AI-HUB/actions/runs/50415007468) | completed | success |

Jobs on that run:

| Job | Conclusion | Notes |
|-----|------------|-------|
| python | success | ruff, architecture, docs_ru, bandit HIGH, license, sqlite pytest, Alembic on Postgres, RLS suite, integration subset, gitleaks, pip-audit, SBOM |
| compose | success | compose config + restore drill |
| web | success | lint + build; `npm audit` is report-only (`continue-on-error`) |
| vscode-extension | success | typecheck + tests for Factory extension `0.5.1` |
| local-ai | success | unit/regression/e2e fixture + wheel |
| local-ai-windows | success | Windows smoke + wheel |
| container-scan | success | job has `continue-on-error: true`; **not** a P0 gate |
| gates | success | requires python/compose/web/vscode-extension/local-ai/local-ai-windows |

No `cancelled`, `skipped` (job-level), or `in_progress` runs for this SHA. Earlier pushes on 2026-12-18/19 failed CI (`50414445649`, `50413967408`, `50413363561`, `50412785628`) and were superseded by `37fd50f`.

`release.yml` has **no** recorded runs (`gh run list --workflow=release.yml` empty).

Restore drill evidence from CI logs of job `compose` on run `50415007468`:

```text
RESTORE_DRILL_OK duration_sec=13
```

The drill restores a disposable Postgres project and checks `drill_marker`. It does **not** run Hub login/chat/tasks/MCP after restore. Git still contains `docs/releases/RESTORE_DRILL_EVIDENCE.md` with status **NOT RUN** because CI writes evidence on the runner, not back to the repo. Drill meta in the script still seeds `alembic_head: 0009` while code head is `0010`.

### AI-HUB-IDE `d760f6f6b1e76a6f369519453417dde1d5849976`

| Workflow | Run ID | Status | Conclusion |
|----------|--------|--------|------------|
| CI | [50415706741](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50415706741) | completed | success |
| Overlay build | [50415706621](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50415706621) | completed | success |

CI jobs: `overlay-docs`, `extension`, `gallery-security` — all success.

Overlay matrix: `linux-x64` and `windows-x64` success. Platform-mismatched smoke steps are **skipped** (Linux job skips Windows smoke; Windows job skips Linux smoke). Those skipped steps are matrix conditionals, not product tests counted as passed.

No recorded runs for `electron-installer.yml` or `release.yml` at audit time (`gh run list` empty).

## 3. Local baseline commands (this workstation)

Host: Windows 10. Local Python **3.11.9** (CI uses 3.12). Node **v24.22.3**. uv **0.13.6**. Docker CLI **27.1.1** present; **Docker engine not reachable** (`dockerDesktopLinuxEngine` pipe missing). Local Compose / restore / live Postgres were **not** run.

Commands were run **before** writing these docs and **without** product code changes.

### AI-HUB

| Command | Result |
|---------|--------|
| `uv run python scripts/check_version.py` | `version OK: product=0.2.0-pilot pep440=0.2.0a0` |
| `uv run ruff check .` | all checks passed |
| `uv run python scripts/check_architecture.py` | architecture OK |
| `uv run python scripts/check_docs_ru.py` | `docs_ru_ok` |
| `python scripts/check_hub_ide_contract.py` | sibling contract matches; `product=0.2.0-pilot extension=0.5.4` |
| `uv run python scripts/check_license_policy.py` | license policy OK |
| `uv run pytest -q -m "not postgres and not libreoffice"` with `LLM_MOCK=1`, `AIHUB_SKIP_ARQ=1`, `AIHUB_ALLOW_INLINE_TASKS=1`, sqlite | **574 passed, 3 skipped, 14 deselected**, 1 warning, 227.76s (repeat 222.72s) |
| `apps/vscode-extension`: `npm run typecheck` + `npm test` | typecheck OK; **30 passed** |
| Local AI subset (`test_local_runtime_unit`, `test_local_ai_regression`, `test_local_runtime_hardening`, `test_local_ai_e2e`, `test_inference_contracts`) | **51 passed** |

Skipped tests are **not** counted as passed:

| Test | Reason |
|------|--------|
| `tests/test_llm_providers.py:156` | `AIHUB_LLM_EVAL_LIVE` not set |
| `tests/test_local_runtime_integration.py:263` | ollama binary not on PATH |
| `tests/test_mcp_stdio_sandbox.py:221` | fork bomb / killpg semantics differ on Windows |

Deselected: 14 tests marked `postgres` or `libreoffice`. Default pytest uses sqlite + mocks (`LLM_MOCK`, `AIHUB_SKIP_ARQ`). That is **not** a full integration proof.

Warning: `tests/test_mcp_security_regression.py::test_pre_side_effect_revoke_race_denied` — un-awaited `AsyncMock` coroutine in `audit.py`.

### AI-HUB-IDE

| Command | Result |
|---------|--------|
| `python scripts/check_docs_ru.py` | `docs_ru_ok` |
| `node scripts/check-hub-ide-contract.mjs` | sibling Hub contract matches; `extension=0.5.4 host=1.151.0 hub=0.2.0-pilot` |
| `node scripts/check-gallery.mjs` | Open VSX configured; Marketplace absent |
| `extensions/ai-hub`: `npm test` | **52 passed**, 0 failed, 0 skipped |
| `npm run test:update` | **21 passed** |

Electron installer build, desktop launch, install/update/uninstall smoke: **NOT RUN** on this host during this audit. Last recorded installer attempt in `build-metadata/ELECTRON_INSTALLER_STATUS.md`: **success false** (MSB8040 Spectre libs).

## 4. Versions and compatibility

| Item | Value | Source |
|------|-------|--------|
| Hub product | `0.2.0-pilot` | `VERSION` |
| Hub Python package | `0.2.0a0` | root `pyproject.toml` |
| Hub API | `/api/v1` | routers + contract |
| Alembic head | `0010` | `packages/core/alembic/versions/0010_job_envelope.py` |
| Local Runtime API | `1.0.0` (loopback `:8741`) | runtime package / docs |
| Local Runtime package | `0.1.0` | `apps/local-runtime/pyproject.toml` |
| Bridge protocol | `1` | local-bridge / extension |
| IDE extension | `ai-hub` `0.5.4`, publisher `ai-hub` | `AI-HUB-IDE/extensions/ai-hub/package.json` |
| Factory extension | `ai-hub-factory` `0.5.1`, publisher `ai-hub-factory` | `AI-HUB/apps/vscode-extension/package.json` |
| Contract pin | extension `0.5.4`, Hub `0.2.0-pilot`, host `1.151.0` | `docs/contracts/HUB_IDE_CONTRACT.json` (identical sibling copies; local check passed) |
| Code-OSS pin | tag `1.151.0`, SHA `b0a88f1ae0e77a6c2f8c67a67ff4f514ab307a97` | `AI-HUB-IDE/UPSTREAM` |
| Electron target | `43.8.13` | `UPSTREAM` |
| IDE Node | `24.22.3` | `UPSTREAM` / `.nvmrc` |
| Hub CI Node | `20` | `.github/workflows/ci.yml` |
| `engines.vscode` | `^1.90.0` | both extension manifests |
| Auth | JWT access/refresh in SecretStorage; provider secrets server-side | contract |

Version drift (actual, not docs-only):

- Contract and IDE source: extension **0.5.4**.
- Hub Factory extension: **0.5.1**.
- IDE `CHANGELOG.md` stops at **0.5.3**.
- Hub `docs/releases/COMPATIBILITY_MATRIX.md` lists client version `0.5.4` and conflates “IDE or vscode-extension tree”.
- Compatibility matrix evidence field is `contract_unit`, not live Hub↔IDE E2E.

## 5. Compatibility Backend ↔ IDE ↔ Extension ↔ Local Runtime

| Link | Mechanism | Audit status |
|------|-----------|--------------|
| IDE extension ↔ Hub | HTTPS `/api/v1`, JWT, capabilities gate, `/livez` `/readyz` `/health` | `PARTIAL` — contract unit checks pass; live E2E `NOT RUN` in prior reports and not re-run here |
| Factory extension ↔ Hub | HTTPS `/api/v1`, JWT | `PARTIAL` — unit tests pass; not the IDE contract client |
| IDE extension ↔ Local Runtime | loopback `http://127.0.0.1:8741`, bootstrap secret file | `PARTIAL` — client + health poll exist; IDE does not install/start/stop Runtime |
| Hub ↔ Local Runtime | device gateway in API process | `PARTIAL` — registry is in-process (`packages/agents/.../device_gateway/registry.py`) |
| Minimum Hub | contract range `0.2.0`–`0.3.99` | documented |
| Minimum host | VS Code/Code-OSS `1.90.0`; recommended `1.151.0` | documented |

## 6. Local artifacts folder

`D:\Project\AI-HUB-COMPONENTS\artifacts\` **does not exist**. No `.vsix`, no desktop installer, no SHA-256 manifest on this PC for the commercial handoff required by the master contract.

## 7. What this baseline does **not** prove

- Production readiness or Stable IDE distribution.
- Multi-replica HA.
- Live LLM quality.
- Desktop installer install/update/uninstall.
- Signed releases.
- GitHub Packages contents (token scope).
- Live Postgres login under `aihub_app` + fail-closed RLS (Docker engine unavailable locally; CI RLS job does not exercise `/api/v1/auth/login`).

See [REPOSITORY_MAP.md](REPOSITORY_MAP.md), [GAP_ANALYSIS.md](GAP_ANALYSIS.md), [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md), [PROGRESS.md](PROGRESS.md).
