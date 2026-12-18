# MCP security (summary)

Canonical deep docs: [MCP_AUTHORIZATION.md](MCP_AUTHORIZATION.md), [MCP_STDIO_SANDBOX.md](MCP_STDIO_SANDBOX.md), [OUTBOUND_NETWORK_POLICY.md](OUTBOUND_NETWORK_POLICY.md).

## Defaults

- Deny by default; grant hub/project/tool scoped; re-check before invoke; revoke soft-hides.
- Production STDIO: container sandbox only (`AIHUB_EXECUTION_PROFILE=production`); no docker.sock; fail closed if runtime missing.
- HTTP MCP: pin-IP transport, block private/link-local/metadata, no redirect bypass of policy.

## Regression

```bash
uv run pytest -q tests/test_mcp_authz_grants.py tests/test_mcp_stdio_sandbox.py \
  tests/test_mcp_network_security.py tests/test_mcp_runtime_lifecycle.py \
  tests/test_outbound_policy.py
```
