# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| `main` / `0.2.x-pilot` | Yes — active development |
| Older tags / forks | Best-effort only |

This project is a **self-hosted pilot**, not a certified cloud SaaS. There are **no SOC2 / ISO / pen-test certifications** claimed.

## Reporting a vulnerability

**Do not** open a public GitHub Issue with exploit details.

1. Prefer **GitHub Security Advisories** (Private vulnerability reporting) on this repository, if enabled.
2. Otherwise email the maintainers listed in [docs/engineering/RELEASE.md](docs/engineering/RELEASE.md) with:
   - affected component / version / commit SHA if known
   - reproduction steps (minimal)
   - impact (auth bypass, cross-hub read, RCE, secret leak, etc.)
   - whether a fix is already known

We aim to acknowledge within **7 days** and to share a remediation plan when validated. Disclosure timing is coordinated with the reporter.

## Scope highlights

In scope examples:

- Cross-hub / cross-user data exposure
- Authn/authz bypass, JWT/session issues
- Secret leakage via logs, prompts, tool traces, artifacts, or APIs
- Unsafe tool / MCP / SSH / local-bridge execution paths
- Supply-chain issues in release artifacts we publish

Out of scope examples:

- Denial of service against a self-hosted instance you control
- Issues requiring already-compromised host secrets (`secrets.env`)
- Vulnerabilities only in third-party model providers

## Security documentation

- Threat model & controls: [docs/security.md](docs/security.md)
- Privacy / data flow: [docs/privacy.md](docs/privacy.md)
- Feature honesty (what is *not* GA): [docs/features.md](docs/features.md)
- Known engineering risks: [docs/engineering/TECHNICAL_DEBT.md](docs/engineering/TECHNICAL_DEBT.md)
