# Безопасность MCP (кратко)

Канонические подробные docs: [MCP_AUTHORIZATION.ru.md](MCP_AUTHORIZATION.ru.md), [MCP_STDIO_SANDBOX.ru.md](MCP_STDIO_SANDBOX.ru.md), [OUTBOUND_NETWORK_POLICY.ru.md](OUTBOUND_NETWORK_POLICY.ru.md).

## Defaults

- Deny by default; grant hub/project/tool scoped; re-check перед invoke; revoke soft-hides.
- Production STDIO: только container sandbox (`AIHUB_EXECUTION_PROFILE=production`); без docker.sock; fail closed, если runtime отсутствует.
- HTTP MCP: pin-IP transport, блок private/link-local/metadata, без redirect bypass policy.

## Regression

```bash
uv run pytest -q tests/test_mcp_authz_grants.py tests/test_mcp_stdio_sandbox.py \
  tests/test_mcp_network_security.py tests/test_mcp_runtime_lifecycle.py \
  tests/test_outbound_policy.py
```