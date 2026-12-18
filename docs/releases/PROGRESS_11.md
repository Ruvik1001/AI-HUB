# PROGRESS — Prompt 11 (Integration platform)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | user PROMPT 11 (connectors / GitHub / tracker / calendar / meetings / notify) |
| Status | **DONE_WITH_LIMITATIONS** |
| Live OAuth/API E2E (GitHub/Linear/Google/Telegram) | **NOT RUN** |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–11 uncommitted) |

## Scope

Unified typed connector framework (not one generic HTTP handler) with honest per-category readiness. Priority verticals: GitHub, Linear (tracker), Google Calendar, meeting ingest, Telegram notify. Security: PKCE, HEALTH-before-connected, encrypted tokens, webhook HMAC, consent.

## Findings

| Item | Result |
|------|--------|
| Framework vs generic HTTP | **Met** — registry of typed connectors |
| Category “ready” without E2E | **Avoided** — readiness/live_e2e/mock_e2e on manifests |
| GitLab / Jira / Slack / email / MS Graph | **not_shipped** (catalog gaps) |
| G-04 live GH coding | still **NOT RUN** |
| G-05 echo non-GitHub | still **Open** |

## Implemented

- Contract: readiness/category/live_e2e/mock_e2e; authorize_url PKCE param
- OAuth start wires S256 challenge into provider authorize URLs
- `complete_oauth`: status `connecting` → HEALTH → `connected` or `error`
- Diagnostics API + connection public fields (health/sync/error, no tokens)
- Catalog `?full=true` + `NOT_SHIPPED` list
- Telegram notify connector (channel/env bot; Slack/email not claimed)
- Calendar create idempotency key + timezone in mock path
- Admin UI `/integrations`
- Docs EN/RU honesty; product capabilities detail

## Tests

| Command | Result |
|---------|--------|
| `pytest tests/test_integrations_prompt11.py tests/test_integrations_framework.py -q` | **15 passed** |
| Live provider OAuth / webhook / Telegram send | **NOT RUN** |

## Security impact

- PKCE attached; health gate before “connected”
- Tokens encrypted; diagnostics redacts secrets
- Multi-user isolation on execute/get
- Webhook tamper/replay helpers covered in unit tests
- OAuth state still **in-process memory** (multi-worker limitation documented)

## Migration

- Use `AIHUB_INTEGRATIONS_MOCK=1` for offline
- Production: set `INTEGRATION_SECRET_KEY`, provider OAuth secrets, webhook secrets
- UI `/integrations` for revoke/diagnostics
- Do not claim GitLab/Jira/Slack/email ready

## Known limitations

- No durable OAuth state store / polling worker product
- Live Linear/Google token exchange still `NotImplementedError` without mock
- Meeting is consent+ingest vertical, not Zoom/Meet/Teams API product
- Telegram is channel bridge, not full SaaS OAuth connector

## Next

Optional: Redis OAuth state; staging live GitHub OAuth smoke; close G-05 echo for non-GitHub intake.
