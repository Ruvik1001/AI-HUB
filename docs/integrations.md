# Integration framework

First-party SaaS connectors live in `packages/integrations`. They do **not** replace MCP and do **not** rewrite chat orchestration. Agents call Hub APIs / tools; connectors own OAuth, webhooks, sync cursors, and encrypted credentials.

**Not** one generic HTTP handler — each provider is a typed connector implementing the shared contract.

## Principles

| Rule | Detail |
|------|--------|
| Tokens | Fernet `secret_blob` on `integration_connections` — never JSON configs, audit bodies, or LLM prompts |
| Connected | Status becomes `connected` only after `HEALTH` succeeds post-OAuth |
| PKCE | OAuth start attaches S256 `code_challenge`; verifier stays in state until callback |
| Grants | Writes use `requires_approval` / Hub task `waiting_approval` |
| Consent | Calendar OAuth ≠ meeting transcript consent |
| Idempotency | Webhook `delivery_fingerprint` unique per hub; calendar create uses client idempotency key |
| Tenancy | Tables RLS-enabled (Alembic `0004`); execute scoped to owner user |

## Category readiness (honest)

| Category | First connector | Readiness | Mock E2E | Live E2E |
|----------|-----------------|-----------|----------|----------|
| Repository | **GitHub** | beta | pass | **NOT RUN** |
| Tracker | **Linear** (Jira not shipped) | experimental | pass | **NOT RUN** |
| Calendar | **Google Calendar** (MS Graph not shipped) | experimental | pass | **NOT RUN** |
| Meeting | **meeting** ingest (Zoom/Meet/Teams live not shipped) | experimental | pass | **NOT RUN** |
| Notify | **telegram_notify** channel (Slack/email not shipped) | beta/experimental | pass | **NOT RUN** |

`GET /api/v1/integrations/connectors?full=true` returns `not_shipped` gaps (GitLab, Jira, Slack, email, MS Graph, Zoom).

## API

- `GET /api/v1/integrations/connectors` — capability manifests (+ `?full=true` gaps)
- `GET /api/v1/integrations/connections` — connections (**no tokens**)
- `POST /api/v1/integrations/oauth/start` → `{authorize_url, state, code_challenge, pkce}`
- `POST /api/v1/integrations/oauth/callback` `{state, code}`
- `POST /api/v1/integrations/connections/{id}/execute` `{op, args, approved?}`
- `POST /api/v1/integrations/connections/{id}/diagnostics` — health + cursors
- `POST /api/v1/integrations/connections/{id}/revoke`
- `PATCH /api/v1/integrations/connections/{id}/consent` — meeting transcript consent only
- `POST /api/v1/integrations/webhooks/{provider}?hub_user_id=` — signature-validated ingest

Admin UI: `/integrations`.

## Security checklist

- [x] PKCE on authorize URL
- [x] Connected only after HEALTH
- [x] Viewer cannot connect
- [x] Create issue/PR/event requires `approved=true`
- [x] External calendar invites need `_invite_confirmed`
- [x] Replay: same delivery → `deduped: true`
- [x] Revoke clears `secret_blob`
- [ ] Multi-worker OAuth state store (currently in-process memory — document single-worker or sticky session)
- [ ] Live GitHub/Linear/Google OAuth E2E in staging

## Env

`AIHUB_INTEGRATIONS_MOCK=1` for offline tests. Live GitHub: `GITHUB_OAUTH_CLIENT_ID/SECRET`, webhook secret. Encryption: `INTEGRATION_SECRET_KEY`. Telegram notify: `TELEGRAM_BOT_TOKEN` (env; not stored as user OAuth token).

Russian: [integrations.ru.md](integrations.ru.md) if present; else this file is canonical.
