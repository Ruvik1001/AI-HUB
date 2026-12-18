# Open-source readiness checklist

Acceptance for Prompt 22: a new developer can **build, test, and send a small PR from docs alone**; an operator can run a **secure pilot** from documented secrets templates — no maintainer side-channel.

| Area | Status | Evidence |
|------|--------|----------|
| README EN/RU | **PASS** | root README* |
| LICENSE MIT | **PASS** | `LICENSE` |
| Third-party notices | **PASS** (generated) | `THIRD_PARTY_NOTICES.md`; regenerate via `scripts/gen_third_party_notices.py` |
| CONTRIBUTING / CoC / SECURITY | **PASS** | root + `.ru` where required |
| Issue/PR templates | **PASS** | `.github/` |
| Maintainers map | **PASS** | `MAINTAINERS.md` |
| Support / triage / cadence / deprecation | **PASS** | this folder |
| Devcontainer | **PASS** (scaffold) | `.devcontainer/` — full Compose inside container optional |
| One-command lint/test | **PASS** | `scripts/dev_check.sh` / `scripts/dev_check.ps1` |
| ADRs | **PASS** | `docs/engineering/ADR/` |
| Feature honesty | **PASS** | `docs/features.md` |
| SBOM / checksums in release workflow | **Partial** | present in `release.yml`; Cosign **UNVERIFIED** |
| Live UI screenshots from current build | **NOT RUN** | diagrams in `docs/assets/` only |
| Commercial support/SLA | **absent** (intentional) | [SUPPORT.md](SUPPORT.md) |
| Trademark / counsel review | **UNVERIFIED** | do not claim cleared marks |

Russian: [OSS_READINESS.ru.md](OSS_READINESS.ru.md).
