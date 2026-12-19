# Deployment guide

**English** | [Русский](DEPLOYMENT_GUIDE.ru.md)

This kit deploys the existing Docker Compose profiles. It does not add Kubernetes, Helm, or a second stack. Backend remains a **dedicated pilot**, not production GA.

## Target model

| Item | Supported now |
|------|----------------|
| Install method | Docker Compose on one host (`deploy/docker/docker-compose.prod.yml`) |
| Split workers | `docker-compose.scale.yml` / `workers-remote.yml` |
| OS / arch | Linux x86_64 with Docker Engine + Compose v2. Windows/macOS are for local smoke only |
| Minimum resources | 4 vCPU / 8 GB RAM / 40 GB disk starting point; unmeasured load |
| Recommended | 8 vCPU / 16 GB RAM / 100 GB disk |
| Ports | API `8100`, optional web `3100`. Do not publish Postgres, Redis, MCP gateway, or Local Runtime |
| TLS / DNS | Terminate TLS on a reverse proxy in front of API/web. HTTP is for trusted local smoke only |
| Data | PostgreSQL 16, Redis 7 AOF, volumes `aihub_pgdata`, `aihub_redis`, `aihub_hub_files`, `aihub_voice_models` |
| Secrets | `instances/<id>/secrets.env` (gitignored). Never bake into images |
| Health | `/livez` liveness; production `/readyz` requires DB + Redis + worker heartbeat |
| Updates | Pin image digest or immutable tag. Backup, migrate once, wait `/readyz` |
| HA | Not implemented |

Services: postgres, redis, migrate (one-shot), mcp-gateway, api, worker. Optional profiles: `web`, `bot`.

The production API image includes the voice extra by default (`AIHUB_WITH_VOICE=1`). PyAV is pinned to a wheel-bearing `14.2.0` because `14.4.0` currently publishes source only and cannot build on Debian 12 FFmpeg 5.

Network: API and web may be published; database and Redis stay on the internal Compose network. Firewall should allow 80/443 to the proxy and SSH from the operator network only.

## Commands (from this PC, after a later authorized server session)

```bash
./deploy/scripts/preflight.sh --instance myhub --dry-run
./deploy/scripts/plan.sh --instance myhub --dry-run
# set instances/myhub/hub.yaml hub_id to myhub before install
python deploy/scripts/generate_secrets.py --instance myhub
./deploy/scripts/install.sh --instance myhub --dry-run
./deploy/scripts/install.sh --instance myhub
./deploy/scripts/healthcheck.sh --instance myhub
./deploy/scripts/diagnostic_bundle.sh --instance myhub
```

Do not run production install from this prompt. Prompt 09 is a separate authorized step.

## Credentials needed later (do not paste into chat)

- SSH host, user, and key or agent — OS credential store / SSH agent
- Deploy account with Docker rights, without root login if possible
- DNS/TLS material if the proxy is not already configured
- Provider API keys entered into `secrets.env` on the server, not into Git or chat
- Backup escrow location for dumps and the backup key

See [SERVER_PREFLIGHT.md](SERVER_PREFLIGHT.md), [SECRETS_SETUP.md](SECRETS_SETUP.md), [BACKUP_RESTORE.md](BACKUP_RESTORE.md), [ROLLBACK.md](ROLLBACK.md), [ACCEPTANCE_TEST_PLAN.md](ACCEPTANCE_TEST_PLAN.md), [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
