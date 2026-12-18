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
| MCP in chat | **beta** | SDK 2.3.0; STDIO+Streamable HTTP+session pool; grant recheck; SSRF pin-IP; sandbox fail-closed — **not MCP GA** (live container E2E NOT RUN) |
| Coding sandbox | experimental / disabled | Docker hardening unit-tested |
| Operator / structured SSH | beta | Free-form shell gated |
| Telegram | beta / config_required | Token required |
| VS Code extension | beta | `0.5.4` (IDE tree / contract); typed local_exec; production denies free-form shell |
| Local execution / PC bridge | beta | Argv catalog + scrubbed env + staging; not arbitrary RCE |
| Usage & budgets | ready | Hard stop + reservation race tests; admin shows fingerprints only |
| Models / providers | beta / config_required | Honest `adapter_ready`; Anthropic native not wired; live provider matrix opt-in |
| Memory | beta | |
| Skills | beta | Versioned manifests + lifecycle + deps + CI evals; live chat tool-steering E2E NOT RUN (G-11) |
| Artifact Factory (DOCX/PPTX) | beta | Structural QA always; `visual_qa_ready` only with LibreOffice — else `visual_check_not_performed` |
| Integrations (GitHub/Linear/Calendar/Meeting/Telegram) | beta | Typed connectors; mock E2E; live OAuth NOT RUN; GitLab/Jira/Slack/email not shipped |
| Ops / incidents | beta | PG-persisted incidents + durable dedup; L0–L4 policy; simulated runbooks; live alerts/chaos NOT RUN |
| Observability / SLO | beta | Metrics+probes+SLO+dashboards/alerts; load/chaos harnesses shipped; prod scrape & chaos **NOT RUN** (no 99.9% claims) |
| Web control plane UX | beta | Setup wizard, context bar, capability-truthful badges, EN/RU chrome; Playwright E2E **NOT RUN**; OAuth Connect UI limited |
| Multi-tenant SaaS | **absent** | One Compose hub ≈ one DB; `hub_id` filters + **partial** RLS (worker GUC risk — TD-001) |
| Signed releases / SBOM attestation | **partial** | CycloneDX SBOM + digests in release workflow; Cosign **UNVERIFIED** until OIDC publish PASS — **signing not claimed** |
| Commercial quotas / feature flags | documented-only | `HubConfig.features` largely unused |

## Explicit non-claims

- No invented uptime %, cost savings, or model quality scores
- No SOC2 / ISO / “enterprise certified” language
- Stack is **OpenAI-compatible ModelRouter** — optional LiteLLM *gateway* config exists; the `litellm` Python package is **not** required
- PostgreSQL is required; **pgvector is not** in current migrations
- Cross-user isolation relies on app filters + RLS; treat multi-hub-on-one-DB as a landmine until TD-001 is closed

Russian: [features.ru.md](features.ru.md). Engineering detail: [engineering/CURRENT_STATE.md](engineering/CURRENT_STATE.md), [engineering/TECHNICAL_DEBT.md](engineering/TECHNICAL_DEBT.md).

**Acceptance:** independent review [engineering/FINAL_ACCEPTANCE.md](engineering/FINAL_ACCEPTANCE.md) — **NO-GO for GA**; conditional pilot only.
