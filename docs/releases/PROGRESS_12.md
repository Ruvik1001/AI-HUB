# PROGRESS — Prompt 12 (Incident management / policy-controlled self-healing)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | user PROMPT 12 |
| Status | **DONE_WITH_LIMITATIONS** |
| Live Sentry / Alertmanager / staging E2E | **NOT RUN** |
| Multi-process chaos | **NOT RUN** |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–12 uncommitted) |

## Scope

Reliable incident-response for connected projects: normalize → dedupe → correlate → classify → plan → approval/policy → allowlisted execute → verify → close. Policy outside the model (L0–L4). Persist through restarts. Beta until live alerts + multi-proc chaos PASS.

## Findings

| Item | Result |
|------|--------|
| G-02 memory SoT | **Mitigated** — PG upsert + durable delivery fingerprint; hydrate on API start |
| Live alert providers | **NOT RUN** |
| Multi-process chaos | **NOT RUN** — status remains **beta** |
| Model self-promote autonomy | **Blocked** — FORBIDDEN_SELF_CHANGES + policy overlays operator-only |

## Implemented

- `store.py`: upsert, load open/list, durable `try_mark_delivery`
- API: persist dirty incidents; hydrate; webhook durable dedup; `POST …/approve`
- `verify_recovery` stability window (`stability_samples` / `health_samples`)
- `workflow.approve` for L3/approval-gated runbooks (policy ceiling re-checked)
- Policy overlays via `register_policy` (not LLM-writable)
- Docs/features/matrix/G-02 honesty

## Tests

| Command | Result |
|---------|--------|
| `pytest tests/test_ops_persistence.py tests/test_ops_incidents.py -q` | **26 passed** |
| Live Sentry→incident→runbook→verify staging | **NOT RUN** |
| Multi-process API kill/restart chaos | **NOT RUN** |

## Security impact

- Allowlisted runbooks only; no command from alert text
- Kill switch / circuit / cooldown / approval for L3+
- Tokens/secrets never in incident evidence by design
- Policy cannot be raised by model improvements

## Migration

- Ensure Alembic `0005` applied
- Set `AIHUB_OPS_WEBHOOK_SECRET` in staging
- Disable sims in prod: `AIHUB_OPS_SIMULATIONS=0`
- Treat handlers as **simulated** until real adapters land

## Known limitations

- L1/L2 handlers still simulated (not real restart/deploy)
- Circuit/kill/correlation caches still process-local
- Grafana-native ingest not separate from OTel
- No worker reclaim loop for long remediations
- Staging “real provider → verify” path **NOT RUN**

## Next

Optional: Redis for circuits/dedup cache; live Alertmanager smoke; multi-proc chaos job.
