# E2E Hub ↔ IDE — Prompt 21

| Поле | Значение |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Hub HEAD | `e2229db` (+ локальные изменения Prompt 21) |
| IDE HEAD | `b2494fc` (+ локальные изменения Prompt 21) |
| Hub `VERSION` | `0.2.0-pilot` |
| Extension | `0.5.4` |
| Host pin | Code-OSS `1.151.0` / SHA `b0a88f1ae0e77a6c2f8c67a67ff4f514ab307a97` |
| SoT | `docs/contracts/HUB_IDE_CONTRACT.json` |
| Images / installers | desktop claimed **empty**; только overlay |
| Production credentials | **не использовались** |

## Среда

| Компонент | Использовано | Метка |
|-----------|------|-------|
| PostgreSQL | unit/optional при наличии | `live` только если compose up |
| Redis | то же | `live` / `mocked` |
| Test MCP | Hub unit/ref HTTP | `mocked` по умолчанию |
| LLM provider | `LLM_MOCK` / fixtures | `mocked` — live **NOT RUN** |
| Code-OSS Electron host | — | **NOT RUN** (Prompt 18) |

## Матрица vs проверенное поведение

| Пара | Result | Evidence |
|------|--------|----------|
| current Hub ↔ current IDE | **PASS (pins + contract unit)** | VERSION, package.json, UPSTREAM, contract, pytest + extension tests |
| current Hub ↔ previous IDE `0.5.3` | **PASS (policy only)** | best-effort; dual-extension install не гонялся |
| new IDE ↔ oldest Hub `0.2.0` | **PASS (policy only)** | `/api/v1`; oldest-image drill **NOT RUN** |

## Сценарии

| # | Scenario | Result | Label |
|---|----------|--------|-------|
| 1 | Clean install → first run → URL → auth → capabilities | **PARTIAL** — Wizard + diagnostics; Electron clean install **NOT RUN** | mocked / code |
| 2 | Provider → chat в IDE | **NOT RUN** live | live NOT RUN |
| 3 | Project → context → Agent plan | **NOT RUN** | live NOT RUN |
| 4 | Approval → sandbox → diff → apply/revert | **NOT RUN** | live NOT RUN |
| 5 | MCP grant → call → revoke → deny | API есть; IDE E2E **NOT RUN** | partial code |
| 6 | Durable task после restart worker | unit есть; live kill **NOT RUN** | live NOT RUN |
| 7 | Artifact → download/open из IDE | **NOT RUN** | live NOT RUN |
| 8 | Hub down / token / incompat / 429 / cancel | Diagnostics unit **PASS**; live **NOT RUN** | mocked unit |
| 9 | Независимые обновления IDE/Hub | Policy **PASS**; live update **NOT RUN** | policy |

## Honesty

Отчёт **не** заявляет live E2E PASS для сценариев 2–8. Строки матрицы `contract_unit` / `matrix_policy` соответствуют evidence выше.
