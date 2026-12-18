# Security

Self-hosted small-team hub. See also root [SECURITY.md](../SECURITY.md) for vulnerability reporting.

## Threat model (STRIDE-lite)

| Component | Spoofing | Tampering | Repudiation | Info disclosure | DoS | Elevation |
|-----------|----------|-----------|-------------|-----------------|-----|-----------|
| Auth (JWT) | Weak/default secrets (TD-024) | Token theft | Audit write-only (TD-016) | Password hashes bcrypt | Login rate limit partial | Role checks on routers |
| API tools | Prompt injection via fetched content | Tool args | Audit on sensitive ops | Secrets redaction / never in tool results | Budget + size limits | Policy engine default-deny |
| MCP STDIO | Malicious server binary | Tool output injection | Grant required | Grant + discover only | Process per call risk | No invoke without grant |
| SSH / Operator | Host key / allowlist | Structured ops only | Operator TTL + audit | Command not free-form by default | Approvals | Owner vs allowlist (TD-002 residual on local_run) |
| VS Code bridge | Session spoof | Path allowlists | Device session | Local code stays on PC | Upload modes | Untrusted workspace limited |
| Worker / DB | — | Task claim | Task audit | **RLS GUC may be unset on worker (TD-001)** | Queue backlog | Hub filter required |
| Webhooks (integrations/ops) | HMAC / tokens | Replay window | Delivery fingerprint | Payload meta only | Rate limit + DLQ | No auto L3+ without approval |
| Artifacts | — | OOXML structural QA | — | No secrets in prompts into files | Size limits | LibreOffice optional |

## Controls (implemented)

| Area | Control |
|------|---------|
| Secrets in git / chat | `.gitignore`, `secrets.env`, SecretStorage, redaction helpers |
| Cross-hub data leak | Hub-scoped queries + Postgres RLS (**partial** — see TD-001) |
| SSH abuse | Allowlist (non-owners), structured ops, free-form off, approvals, known_hosts |
| Local code exfil | VS Code bridge path allowlists, upload modes |
| Supply chain | CI: ruff, pytest, gitleaks, pip-audit; extension typecheck/tests; optional SBOM/Trivy report |
| Ops remediation | Allowlisted versioned runbooks only; kill switch; no model-authored prod shell |

## Residual risks (do not hide)

1. **TD-001** — Worker / non-auth sessions may omit `app.hub_id` while RLS allows all when GUC unset  
2. **TD-002** — `local_run` still string+regex shaped in places  
3. **TD-023** — Open registration abuse surface  
4. **MCP beta** — treat connected STDIO servers as **untrusted code**  
5. No formal pen-test or compliance certification

## Least-privilege runtime (Compose)

- Containers should not run as root where images allow otherwise  
- Publish only needed ports per hub instance  
- Secrets via env files on host — never bake into images  
- Separate Compose project / volumes per hub

## Reporting

Private channel only — see [SECURITY.md](../SECURITY.md). Never post exploit PoCs in public issues.

Russian: [security.ru.md](security.ru.md).
