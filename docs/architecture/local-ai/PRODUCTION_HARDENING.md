# Local AI Platform — Production Hardening (Stage 10)

## Boundaries

| Process | May run models? | May exec tools/shell? |
|---------|-----------------|------------------------|
| VS Code Extension Host | No | Only via existing IDE bridge allowlists |
| Hub API | No | No (delegates to workers / device gateway) |
| Local Inference Runtime | Yes (child engines only) | **No** — chat API rejects `tools` |
| Inference engine (Ollama / llama.cpp / fixture) | Yes | No Hub tools |

## Security controls (Runtime)

- Loopback bind only (`127.0.0.1` / `::1`)
- Bearer token + Origin / `x-aihub-client` on mutating routes
- Rate limit + max body size
- Registry: HTTPS allowlist, zip-slip / symlink / path traversal rejection
- Process manager: allowlisted binaries/args, `shell=False`, max children
- Privilege: `tools` on `/v1/chat/completions` → **403** `tools_forbidden_on_local_runtime`
- Safe logs: secrets and prompt bodies redacted; correlation / task IDs kept

## Resource isolation

Env knobs (prefix `AIHUB_LR_`): `MAX_CONCURRENT`, `MAX_QUEUE`, `MAX_CHILDREN`, `MAX_MESSAGES`, `MAX_MSG_CHARS`, `MAX_INPUT_CHARS`, `MAX_CONTEXT`, `INFERENCE_TIMEOUT`, `MAX_RAM_FRAC`, `MAX_VRAM_FRAC`.

Critical memory pressure → residency idle eviction (no mid-generation unload).

## Observability

- Runtime: `GET /v1/metrics`, counters/gauges (latency, queue, OOM/budget rejects, privilege denies, cancellations, scheduler decisions)
- Hub: `record_inference` (local vs cloud) + `inference_fallback`; device gateway sets `device_connection` on heartbeat
- Tracing: `x-correlation-id` / `x-aihub-task-id` → response `correlation_id` + span tree (no prompt content)

## Diagnostics

```bash
aihub-local-runtime diagnose [--json] [--no-probe]
# or authenticated GET /v1/diagnostics
```

Report includes versions, hardware profile, models/process/residency state, recent error codes, self-check. Secrets and prompts excluded.

## Related

- [FAILURE_MODES.md](./FAILURE_MODES.md)
- [SECURITY.md](./SECURITY.md)
- [LOCAL_EXECUTION_THREAT_MODEL.md](../../security/LOCAL_EXECUTION_THREAT_MODEL.md)
