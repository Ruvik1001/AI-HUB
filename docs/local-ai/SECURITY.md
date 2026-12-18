# Security — Local AI (operator guide)

Canonical analysis: [architecture/local-ai/SECURITY.md](../architecture/local-ai/SECURITY.md).

## Hard rules

- Loopback bind only
- Bearer + Origin / client header on mutating routes
- Registry SSRF / zip-slip / symlink defenses
- Process allowlist (`shell=False`)
- **403** if `tools` sent to Runtime `/v1/chat/completions`
- Engine crash must not kill IDE or Hub

## Operator checklist

1. Keep Runtime on `127.0.0.1`
2. Protect `~/.aihub/local-runtime/secret.txt`
3. Leave device server participation off unless intentional
4. Run `aihub-local-runtime diagnose` after upgrades
