# Feature matrix (honest)

Statuses match `GET /api/v1/product/capabilities` and engineering inventory.  
**Do not** treat marketing copy as stronger than this table.

| Status | Meaning |
|--------|---------|
| `ready` | Works for intended small-team use when configured |
| `beta` | Usable; gaps, mocks, or incomplete E2E |
| `experimental` | On by flag / lab only |
| `config_required` | Code present; needs secrets/providers |
| `disabled` | Off by default |
| `stub` / absent | Not implemented — do not demo as product |

## Product surface

| Feature | Status | Notes / evidence |
|---------|--------|------------------|
| Chat (sync) | ready / config_required | Needs LLM provider or `LLM_MOCK=1`; **streaming not GA** |
| Agents + modes | ready / beta | Ask/Plan/Agent/Debug/Multitask |
| Tasks (ARQ) | ready / degraded | Redis+worker required in prod |
| Projects / indexer | beta | Structure-level; no full AST |
| MCP in chat | **beta** | SDK v2 when server granted; session pool / OAuth / sandbox incomplete — **not MCP GA** |
| Coding sandbox | experimental / disabled | Docker hardening unit-tested |
| Operator / structured SSH | beta | Free-form shell gated |
| Telegram | beta / config_required | Token required |
| VS Code extension | beta | `0.5.1`; coding loop BETA |
| Usage & budgets | ready | Hard stop paths tested |
| Memory | beta | |
| Skills | beta | Catalog + permissions; evals partial |
| Artifact Factory (DOCX/PPTX) | beta | Structural QA; LibreOffice visual QA **optional** (`pytest -m libreoffice`) |
| Integrations (GitHub/Linear/Calendar/Meeting) | beta | Mockable; secrets Fernet-encrypted |
| Ops / incidents | beta | Allowlisted runbooks; in-memory workflow + DB models; L1 handlers simulated |
| Multi-tenant SaaS | **absent** | One Compose hub ≈ one DB; `hub_id` filters + **partial** RLS (worker GUC risk — TD-001) |
| Signed releases / SBOM attestation | **partial** | CI may emit SBOM artifact; **signing not claimed** |
| Commercial quotas / feature flags | documented-only | `HubConfig.features` largely unused |

## Explicit non-claims

- No invented uptime %, cost savings, or model quality scores
- No SOC2 / ISO / “enterprise certified” language
- Stack is **OpenAI-compatible ModelRouter** — optional LiteLLM *gateway* config exists; the `litellm` Python package is **not** required
- PostgreSQL is required; **pgvector is not** in current migrations
- Cross-user isolation relies on app filters + RLS; treat multi-hub-on-one-DB as a landmine until TD-001 is closed

Russian: [features.ru.md](features.ru.md). Engineering detail: [engineering/CURRENT_STATE.md](engineering/CURRENT_STATE.md), [engineering/TECHNICAL_DEBT.md](engineering/TECHNICAL_DEBT.md).

**Acceptance:** independent review [engineering/FINAL_ACCEPTANCE.md](engineering/FINAL_ACCEPTANCE.md) — **NO-GO for GA**; conditional pilot only.
