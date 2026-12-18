# Operations handover — RC 2026-12-18

Audience: on-call / platform operators taking a **limited beta** hub. Full index: [RUNBOOK_INDEX.md](../operations/RUNBOOK_INDEX.md).

## What you are running

| Component | Repo / path | Notes |
|-----------|-------------|--------|
| API / worker / migrate / artifact / bot / web | `AI-HUB` Compose profiles | Non-root images; migrate one-shot |
| IDE overlay | `AI-HUB-IDE` sibling under `AI-HUB-COMPONENTS` | Separate release cadence |
| Extension | Bundled in IDE or `extensions/ai-hub` | JWT in SecretStorage |

## Day-0 checklist (limited beta)

1. Dedicated Postgres **per hub** (or accept SF-01 risk in writing).
2. Set secrets via `deploy/scripts/secrets_wizard.py` / `secrets.env` — never commit.
3. `AIHUB_AUTO_MIGRATE=0` on API in prod-like compose; run migrate job once.
4. Confirm `/livez` + `/readyz` + login + one mock/real chat.
5. MCP STDIO: keep production sandbox; do not mount docker.sock into API.
6. Take a backup **before** any upgrade (`backup.sh`); schedule restore drill before promising durability.
7. Point IDE `aihub.apiUrl` at this hub; use bundled extension (Open VSX publish pending).

## Health & observability

| Endpoint | Use |
|----------|-----|
| `GET /livez` | Process up |
| `GET /readyz` | Dependencies |
| `GET /health` | Operator snapshot + honesty fields |
| `GET /metrics` | Prometheus |
| `GET /api/v1/observability/snapshot` | Trace-oriented debug |

SLO narrative: [OBSERVABILITY_AND_SLO.md](../operations/OBSERVABILITY_AND_SLO.md).

## Incident entry points

| Symptom | Runbook |
|---------|---------|
| API 5xx | [runbooks/api-5xx.md](../operations/runbooks/api-5xx.md) |
| Stuck jobs | [runbooks/stuck-jobs.md](../operations/runbooks/stuck-jobs.md) |
| MCP unhealthy | [runbooks/mcp-server-unhealthy.md](../operations/runbooks/mcp-server-unhealthy.md) |
| Renderer failure | [runbooks/renderer-failure.md](../operations/runbooks/renderer-failure.md) |
| Provider rate limit | [runbooks/provider-rate-limit.md](../operations/runbooks/provider-rate-limit.md) |

Kill switch / ops ceilings: [JOBS_AND_RECOVERY.md](../operations/JOBS_AND_RECOVERY.md) + ops package docs.

## Upgrade / rollback (summary)

1. Backup DB + secrets offline.
2. Promote **immutable image digests** from staging (not “latest”).
3. Migrate once → roll API/workers → 15m health gate.
4. Container rollback = previous digests; schema rollback = restore dump (data loss after backup).

Details: [UPGRADE_AND_ROLLBACK.md](../operations/UPGRADE_AND_ROLLBACK.md), [RELEASE_CHECKLIST.md](../operations/RELEASE_CHECKLIST.md).

## Backup / restore

```bash
./deploy/scripts/backup.sh <instance> ./backups
# drill:
./deploy/scripts/restore_drill.sh   # or CONFIRM=YES ./deploy/scripts/restore.sh <dump>
```

Do **not** mix `install.sh --restore` archive path with `pg_dump` from `backup.sh`.

**RC status:** scripts present; **drill NOT RUN** — no RPO/RTO commitment.

## IDE / gallery ops

- Gallery: Open VSX only ([AI-HUB-IDE docs/extensions.md](https://github.com/Ruvik1001/AI-HUB-IDE/blob/main/docs/extensions.md)).
- Updates: preview/unsigned until `UPDATE_SIGNING_KEY_PEM`; never silent promote to stable.
- Platform and IDE versions pin **independently** — see [COMPATIBILITY_MATRIX.md](COMPATIBILITY_MATRIX.md).

## Security contacts

- Platform: repo `SECURITY.md` / GitHub advisory on `Ruvik1001/AI-HUB`
- IDE distribution: `Ruvik1001/AI-HUB-IDE` SECURITY.md
- Upstream Code-OSS defects: Microsoft vscode SECURITY for pinned SHA

## Handover sign-off (template)

| Role | Name | Date | Notes |
|------|------|------|-------|
| Engineering | | | RC docs read |
| Ops | | | Dedicated DB affirmed; drill scheduled |
| Security | | | SF-01 acceptance recorded |
