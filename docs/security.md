# Security

## Threat themes

| Area | Control |
|------|---------|
| Secrets in git / chat | `.gitignore`, SecretStorage / `secrets.env`, redaction |
| Cross-hub data leak | Hub-scoped queries + Postgres RLS |
| SSH abuse | Allowlist (non-owners), structured ops, free-form off, approvals, known_hosts |
| Local code exfil | VS Code bridge path allowlists, upload modes |
| Supply chain | CI: ruff, pytest, gitleaks, pip-audit |

## Operator Mode

Authenticated elevation with TTL and audit. Does not turn off isolation or secret redaction. Hub **owner** may SSH to any host while Operator Mode is on; others stay on `SSH_ALLOWLIST`.

## Reporting

Private security advisory or maintainer contact — never public exploit detail.
