# Troubleshooting — Local AI

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| IDE shows Runtime offline | Process down / wrong port | `serve`; check `/ready`; Manager reconnect |
| `401 auth_required` | Missing/expired token | Mint via bootstrap secret / IDE client |
| `403 tools_forbidden_on_local_runtime` | Tools in chat body | Use Hub/IDE tools path — not Runtime |
| `507 insufficient_resources` | Budget fit failed | Smaller model, free RAM, or cloud if policy allows |
| `429 queue_full` | Concurrency / queue cap | Retry; raise `AIHUB_LR_MAX_*` carefully |
| `not_ready` / low disk | Disk gate | Free space; check diagnostics |
| Model install fails checksum | Corrupt download | Retry; verify catalog URL allowlist |
| Engine crash | Child exit | Runtime stays up; unload/reload; `diagnose` |
| After Docker RAM drop | Snapshot stale | Scheduler re-select; 28→21 scenario |

Diagnostics: `aihub-local-runtime diagnose --json` or `GET /v1/diagnostics` (no secrets in report).
