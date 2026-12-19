# Troubleshooting

**English** | [Русский](TROUBLESHOOTING.ru.md)

| Symptom | Check | Action |
|---------|-------|--------|
| `/livez` down | `docker compose ps`, API logs | Restart API only after reading logs. Do not delete volumes |
| `/readyz` 503, worker missing | worker `ps`, Redis heartbeat key | Confirm worker started. Production `/readyz` stays closed until heartbeat exists |
| `/readyz` 503, Redis down | Redis health | Restore Redis; do not set `AIHUB_READYZ_SOFT_WORKER` except documented break-glass |
| Install hangs on readiness | worker depends_on API started, not healthy | Use current prod Compose. Old files waited for API healthy and deadlocked |
| Migrate failed | migrate logs, alembic head | Fix forward; do not `DROP DATABASE` |
| Login 401 | seed user, JWT secret mismatch | Recreate only on disposable instances |
| API startup RLS error on `users` | `hub.yaml` `hub_id` vs `HUB_ID` | Make them identical; seed sets RLS from `HUB_ID` |
| Image pull 401 | GHCR login / digest | Pin digest; do not fall back to Docker Hub unqualified tags |
| API image fails building `av` | PyAV version in `uv.lock` | Keep a wheel-bearing pin (`14.2.0`). Source-only `14.4.0` needs FFmpeg 7 |
| Disk full | `df -h`, volume size | Expand disk; prune unused images, not named volumes |
| Backup restore refused | `CONFIRM` / project name | Use disposable project; production restore needs explicit allow flag |

Collect a sanitized bundle with `./deploy/scripts/diagnostic_bundle.sh --instance myhub`.
