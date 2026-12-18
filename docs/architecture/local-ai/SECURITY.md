# Local AI Platform — Security Analysis (Stage 10)

## Attack surfaces

| Surface | Risk | Control |
|---------|------|---------|
| Loopback HTTP API | CSRF / stolen token | Origin allowlist, `x-aihub-client`, bearer HMAC token, rate limit, body cap |
| Bootstrap secret | Local file exfil | `secret.txt` mode local-only; never logged; diagnostics only `secret_present` |
| Pairing / device tokens | Replay / MITM | Outbound-only gateway; nonce store; rate limit; fencing on leases |
| Model download URL | SSRF | HTTPS + host allowlist (`assert_https_url`) |
| Archives / user models | Zip-slip, symlink, traversal | `safe_join`, `assert_no_symlink`, archive member checks |
| Engine spawn | Command injection | Allowlisted binaries/args; no shell; max children |
| Chat `tools` | Privilege escalation via model | **Rejected** on Runtime — tools belong to Hub/IDE bridge |
| Logs / metrics | Prompt / credential leak | Redaction helpers; correlation IDs only |
| Cloud fallback | Data exfil | Privacy policies (`local_only` / grant); no silent cloud when prefer local |
| Resource exhaustion | DoS | Concurrency gate, queue bound, input size, inference timeout, budget gate |

## Privilege boundary (models)

A local model **cannot**:

1. Request tool/shell execution through Runtime `/v1/chat/completions`
2. Read arbitrary host files via Runtime (no FS tools exposed)
3. Spawn processes outside ProcessManager allowlist

Agent/tool execution remains on Hub + IDE local-bridge catalogs (see [LOCAL_EXECUTION_THREAT_MODEL.md](../../security/LOCAL_EXECUTION_THREAT_MODEL.md)).

## Cloud data

Cloud inference only when privacy policy and routing allow. Device gateway default: `participate_in_server_tasks=false`. Metrics never include prompt bodies.

## Verification

Automated: `tests/test_local_runtime_hardening.py`, registry/security unit tests, process policy tests, device gateway tests.
