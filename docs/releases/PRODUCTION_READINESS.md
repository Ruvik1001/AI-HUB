# Production readiness (honest)

See [PRODUCTION_HARDENING_REPORT.md](PRODUCTION_HARDENING_REPORT.md) for the latest evidence-based status.

| Claim | Allowed when |
|-------|----------------|
| Limited beta / internal pilot | Suite green; dedicated DB or fail-closed RLS + `aihub_app`; operators accept NOT RUN gates |
| Single-tenant production | + restore drill measured on target; staging digests; signing/backup keys offline |
| Multi-tenant production | + shared-DB RLS proven with `aihub_app`; pool leak tests; load/chaos |

Do not use “enterprise-grade” / “fully secure” without evidence.
