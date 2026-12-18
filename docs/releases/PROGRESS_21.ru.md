# PROGRESS — Prompt 21 (совместимость Hub ↔ IDE / E2E)

| Поле | Значение |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | user PROMPT 21 |
| Репозитории | **AI-HUB** + **AI-HUB-IDE** |
| Status | **DONE_WITH_LIMITATIONS** |
| Contract unit | **PASS** (`6` pytest) |
| Extension unit | **PASS** (`39` IDE tests) |
| Live Compose + Electron E2E (сценарии 2–8) | **NOT RUN** |
| Push | не выполнялся |
| Hub HEAD | `e2229db` (dirty; Prompt 21 local) |
| IDE HEAD | `b2494fc` (dirty; Prompt 21 local) |

## Scope

Единый SoT для extension/host/API/capabilities; блок `contract` в capabilities; матрица по **проверенным** пинам; expand/contract + diagnostics; capability gate UI; честный E2E-отчёт.

## Сделано (Hub)

- `docs/contracts/HUB_IDE_CONTRACT.json` — SoT (зеркало в IDE)
- `ai_hub_core.contracts.hub_ide`
- capabilities → `contract` (additive)
- Матрицы EN/RU → `1.151.0` / `0.5.4`
- `scripts/check_hub_ide_contract.py`
- `E2E_HUB_IDE_21(.ru).md`

## Сделано (IDE)

- Тот же SoT; check script
- Diagnostics 401/403/429/5xx / DNS-TLS-VPN / not-ready
- `capabilitiesGatePure` + wizard
- Logout → revoke + SecretStorage clear
- `api-matrix` + E2E copy

## Tests

| Command | Result |
|---------|--------|
| check_hub_ide_contract (Hub + IDE) | **OK** |
| `pytest tests/test_hub_ide_contract.py` | **6 passed** |
| IDE `npm test` | **39 passed** |
| Live сценарии 1–9 | **NOT RUN** / PARTIAL |

## Ограничения

Live E2E 2–8 **NOT RUN**; пары previous-IDE / oldest-Hub — policy; G-15 → **Partial**.
