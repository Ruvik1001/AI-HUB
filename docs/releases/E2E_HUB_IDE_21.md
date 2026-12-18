# E2E Hub ↔ IDE — Prompt 21

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Hub HEAD | `e2229db` (+ local Prompt 21 changes) |
| IDE HEAD | `b2494fc` (+ local Prompt 21 changes) |
| Hub `VERSION` | `0.2.0-pilot` |
| Extension | `0.5.4` |
| Host pin | Code-OSS `1.151.0` / SHA `b0a88f1ae0e77a6c2f8c67a67ff4f514ab307a97` |
| SoT | `docs/contracts/HUB_IDE_CONTRACT.json` |
| Images / installers | desktop claimed **empty**; overlay package only |
| Production credentials | **not used** |

## Environment

| Component | Used | Label |
|-----------|------|-------|
| PostgreSQL | unit/optional marks when available | `live` only if compose up |
| Redis | same | `live` / `mocked` |
| Test MCP servers | Hub unit/ref HTTP | `mocked` default |
| LLM provider | `LLM_MOCK` / fixtures | `mocked` — live opt-in **NOT RUN** here |
| Code-OSS Electron host | — | **NOT RUN** (desktop pipeline blocked Prompt 18) |

## Compatibility matrix vs tested behavior

| Pair | Result | Evidence |
|------|--------|----------|
| current Hub ↔ current IDE | **PASS (pins + contract unit)** | VERSION, package.json, UPSTREAM, contract JSON, pytest + extension tests |
| current Hub ↔ previous IDE `0.5.3` | **PASS (policy only)** | documented best-effort; no live dual-extension install |
| new IDE ↔ oldest Hub `0.2.0` | **PASS (policy only)** | `/api/v1` expand/contract; no live oldest-image drill |

## Scenarios

| # | Scenario | Result | Label |
|---|----------|--------|-------|
| 1 | Clean IDE install → first run → Hub URL → auth → capability check | **PARTIAL** — Setup Wizard + diagnostics unit; full Electron clean install **NOT RUN** | mocked / code |
| 2 | Provider on Hub → chat in IDE | **NOT RUN** live; wizard/capabilities gate **PASS** unit | live NOT RUN |
| 3 | Project selection → code context → Agent plan | **NOT RUN** | live NOT RUN |
| 4 | Approval → sandboxed op → diff → apply/revert | **NOT RUN** end-to-end | live NOT RUN |
| 5 | MCP grant → call → revoke → denied | Hub MCP revoke API exists; IDE E2E **NOT RUN** | partial code |
| 6 | Durable task after worker restart; IDE reconnect | Hub durable jobs unit; live kill/restart **NOT RUN** (G-07) | live NOT RUN |
| 7 | Artifact in Hub → download/open from IDE | **NOT RUN** | live NOT RUN |
| 8 | Hub down / token expired / API incompatible / 429 / cancel | Diagnostics messages **PASS** unit (401/403/429/5xx/unreachable/not_ready); live drill **NOT RUN** | mocked unit |
| 9 | IDE update without Hub / Hub without IDE | Policy **PASS** (docs + independent versioning); live channel update **NOT RUN** | policy |

## Commands run (this pass)

| Command | Result |
|---------|--------|
| `python scripts/check_hub_ide_contract.py` | **OK** |
| `pytest tests/test_hub_ide_contract.py` | **6 passed** |
| IDE `npm test` (extension) | **39 passed** |
| IDE `node scripts/check-hub-ide-contract.mjs` | **OK** |
| Full Compose + Electron E2E suite | **NOT RUN** |

## Honesty

This report does **not** claim live E2E PASS for scenarios 2–8. Compatibility matrix rows marked `contract_unit` / `matrix_policy` match evidence above — not aspiration.
