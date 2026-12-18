# MCP security (summary)

Canonical deep docs: [MCP_AUTHORIZATION.md](MCP_AUTHORIZATION.md), [MCP_STDIO_SANDBOX.md](MCP_STDIO_SANDBOX.md), [OUTBOUND_NETWORK_POLICY.md](OUTBOUND_NETWORK_POLICY.md).  
Operations: [MCP_OPERATIONS.md](../integrations/MCP_OPERATIONS.md).

**GA:** not claimed. Capability APIs report `ga_claim: false` until CI/staging E2E vs sandbox + reference servers PASS.

## Defaults

- Deny by default; grant hub/project/tool scoped; re-check immediately before side effect; revoke soft-hides.
- Tool list cache ≠ authorization (grant epoch + live evaluate).
- Production STDIO: container sandbox only (`AIHUB_EXECUTION_PROFILE=production`); no docker.sock; fail closed if runtime missing; host mode only with explicit trusted-local lab flags.
- HTTP MCP: pin-IP transport, block private/link-local/metadata, re-authorize redirects, strip credentials on cross-origin redirect, no TLS downgrade via policy, per-server egress allowlist; secrets must not follow to another origin.

## Remote HTTP threats covered (unit / harness)

| Threat | Control |
|--------|---------|
| SSRF to private/link-local/metadata | `authorize_mcp_url` / outbound policy |
| DNS rebinding / resolve flip | Resolve then pin IP; re-check destination |
| IPv4/IPv6 parsing tricks | Policy parser + blocked ranges |
| Redirect to private | `safe_follow_redirects` re-authorize each hop |
| Credential forwarding | Strip `Authorization` on cross-origin |
| Query tokens | Rejected in URL validation |

## STDIO sandbox

Non-root, read-only rootfs, no privileged, no host network, no docker.sock, scoped mounts, memory/CPU/pids/time/output limits, scrubbed env, egress denied by default. Missing runtime → fail closed.

## Reliability / audit

Structured errors + correlation IDs, lifecycle health on server records, circuit breakers, bounded retries only for safe/idempotent ops, cancellation propagation, output truncation, secret redaction in error details.

## Regression

```bash
uv run python -m pytest -q tests -k "mcp or outbound_policy"
```

Include: authz grants, STDIO sandbox, network security, runtime lifecycle, session pool, Streamable HTTP reference server, chat tool loop, security regression.
