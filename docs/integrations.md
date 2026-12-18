# Integration framework

First-party SaaS connectors live in `packages/integrations`. They do **not** replace MCP and do **not** rewrite chat orchestration. Agents call Hub APIs / tools; connectors own OAuth, webhooks, sync cursors, and encrypted credentials.

## Principles

| Rule | Detail |
|------|--------|
| Tokens | Fernet `secret_blob` on `integration_connections` — never JSON configs, audit bodies, or LLM prompts |
| Grants | Writes use `requires_approval` / Hub task `waiting_approval` |
| Consent | Calendar OAuth ≠ meeting transcript consent |
| Idempotency | Webhook `delivery_fingerprint` unique per hub; task dedupe by `provider+external_id` |
| Tenancy | Tables RLS-enabled (Alembic `0004`) |

## Providers (v1)

| Provider | Status | Ops |
|----------|--------|-----|
| **github** | E2E vertical (mock + live OAuth env) | repos, issues, PRs, checks, webhooks → tasks |
| **linear** | Task-tracker vertical (mock-first) | list/create/update issues |
| **google_calendar** | Calendar vertical (mock-first) | events, meeting prep metadata, invite confirmation |
| **meeting** | Ingestion vertical | transcript only with `meta.transcript_consent=true` |

Set `AIHUB_INTEGRATIONS_MOCK=1` for offline tests. Live GitHub: `GITHUB_OAUTH_CLIENT_ID/SECRET`, webhook `GITHUB_WEBHOOK_SECRET` or `INTEGRATION_WEBHOOK_SECRET`. Encryption key: `INTEGRATION_SECRET_KEY` (recommended in production).

## API

- `GET /api/v1/integrations/connectors` — capability manifests
- `GET /api/v1/integrations/connections` — connections (**no tokens**)
- `POST /api/v1/integrations/oauth/start` → `{authorize_url, state}`
- `POST /api/v1/integrations/oauth/callback` `{state, code}`
- `POST /api/v1/integrations/connections/{id}/execute` `{op, args, approved?}`
- `POST /api/v1/integrations/connections/{id}/revoke`
- `PATCH /api/v1/integrations/connections/{id}/consent` — meeting transcript consent only
- `POST /api/v1/integrations/webhooks/{provider}?hub_user_id=` — signature-validated ingest

## Task lifecycle (checkpoint)

Intake stores durable fields on `tasks.checkpoint`:

`source`, `scope`, `acceptance_criteria`, `risk`, `execution_plan`, `plan_step`, `run_ids`, `artifacts`, `pr_links`, `approvals`, `retries`, `idempotency_key`.

Plan steps: intake → normalize → triage → plan → approval → isolated_execution → tests → pr_or_artifact → review → merge_deploy_policy → verification → close.

Worker restart-safe: state is in Postgres `tasks`, not in-memory.

## Data access & retention

- Default retention hint per connector (`retention_days_default`); meeting transcripts default **30** days.
- Webhook storage keeps **payload_meta** only (keys / external ids), not full secret-bearing bodies.
- PII: meeting ingest marks `pii_redacted`; push to Linear/GitHub stays draft until user confirms action items.

## Security checklist

- [ ] Viewer cannot approve external writes
- [ ] Create issue/PR/event requires `approved=true`
- [ ] External calendar invites need `_invite_confirmed`
- [ ] Replay: same `X-GitHub-Delivery` → `deduped: true`, no second task
- [ ] Revoke clears `secret_blob` and sets `status=revoked`
