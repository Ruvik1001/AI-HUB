# Безопасность MCP (кратко)

Канонические docs: [MCP_AUTHORIZATION.ru.md](MCP_AUTHORIZATION.ru.md), [MCP_STDIO_SANDBOX.ru.md](MCP_STDIO_SANDBOX.ru.md), [OUTBOUND_NETWORK_POLICY.ru.md](OUTBOUND_NETWORK_POLICY.ru.md).  
Эксплуатация: [MCP_OPERATIONS.ru.md](../integrations/MCP_OPERATIONS.ru.md).

**GA:** не заявляется. Capability API: `ga_claim: false`, пока E2E sandbox + reference servers в CI/staging не PASS.

## Defaults

- Deny by default; grant hub/project/tool; повторная проверка перед side effect; revoke soft-hides.
- Кэш списка tools ≠ authorization.
- Production STDIO: только container sandbox; без docker.sock; fail closed без runtime; host только explicit trusted-local lab.
- HTTP MCP: pin-IP, блок private/link-local/metadata, re-authorize redirects, strip credentials cross-origin, per-server egress allowlist.

## Regression

```bash
uv run python -m pytest -q tests -k "mcp or outbound_policy"
```
