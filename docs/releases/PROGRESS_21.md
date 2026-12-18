# PROGRESS — Prompt 21 (Hub ↔ IDE compatibility / E2E acceptance)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | user PROMPT 21 |
| Repos | **AI-HUB** + **AI-HUB-IDE** |
| Status | **DONE_WITH_LIMITATIONS** |
| Contract unit | **PASS** (`6` pytest) |
| Extension unit | **PASS** (`39` IDE tests; includes matrix + capability gate) |
| Live Compose + Electron E2E (scenarios 2–8) | **NOT RUN** |
| Push | not performed (Rule 10) |
| Hub HEAD (baseline) | `e2229db` (dirty; Prompt 21 local) |
| IDE HEAD (baseline) | `b2494fc` (dirty; Prompt 21 local) |

## Scope

Single source of truth for extension/host/API/capabilities; OpenAPI-shaped capabilities `contract` block; compatibility matrix synced to **tested** pins; expand/contract + diagnostics; capability-gated UI helpers; honest E2E report.

## Implemented (Hub)

- `docs/contracts/HUB_IDE_CONTRACT.json` — SoT (mirrored in IDE)
- `ai_hub_core.contracts.hub_ide` — load/evaluate/matrix/feature gate
- `GET /api/v1/product/capabilities` → additive `contract` block (expand-safe)
- Matrices: releases + ops EN/RU → Code-OSS `1.151.0`, extension `0.5.4`
- `scripts/check_hub_ide_contract.py` — VERSION + sibling sync + UPSTREAM pin
- `docs/releases/E2E_HUB_IDE_21(.ru).md` — scenario honesty

## Implemented (IDE)

- Same SoT JSON; `scripts/check-hub-ide-contract.mjs`
- Diagnostics: DNS/TLS/VPN, 401/403/429/5xx, not-ready; authenticated capabilities probe
- `capabilitiesGatePure` — unsupported/config_required/disabled not actionable
- Setup wizard logs capability gate; logout calls `/api/v1/auth/logout` then clears SecretStorage
- `docs/api-matrix(.ru).md` + E2E copy

## Tests

| Command | Result |
|---------|--------|
| `python scripts/check_hub_ide_contract.py` | **OK** (sibling match; `0.2.0-pilot` / `0.5.4`) |
| `pytest tests/test_hub_ide_contract.py` | **6 passed** |
| IDE `node scripts/check-hub-ide-contract.mjs` | **OK** |
| IDE `npm test` (extensions/ai-hub) | **39 passed** |
| Full PG+Redis+MCP+provider+Electron scenarios 1–9 live | **NOT RUN** |

## Known limitations

- Live E2E scenarios 2–8 remain **NOT RUN** (no production credentials; Electron desktop installers empty per Prompt 18)
- Matrix pairs previous-IDE / oldest-Hub are **policy** evidence, not dual-install drills
- G-15 commercial gap → **Partial** (contract + unit; live E2E open)

## Acceptance residual

Reproducible report links commits, pins, and command output. Compatibility matrix matches **tested** behavior (`contract_unit` / `matrix_policy`) — not intention. Live green bar for all nine scenarios still required before commercial GA claim.
