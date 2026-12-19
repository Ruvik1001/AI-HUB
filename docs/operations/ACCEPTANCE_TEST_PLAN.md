# Acceptance test plan

**English** | [Русский](ACCEPTANCE_TEST_PLAN.ru.md)

Only claimed pilot surfaces are listed. Live provider calls, payments, and outbound mail stay in sandbox/test tenants.

| Feature | Expected | Automated | Manual / E2E | Credentials | Safe mode | Acceptance | Result |
|---------|----------|-----------|--------------|-------------|-----------|------------|--------|
| API liveness | `/livez` 200 without deps | `tests/test_readyz_production.py` | curl after deploy | none | local/dev | 200 | CI unit |
| API readiness | prod `/readyz` needs DB+Redis+worker | same + compose smoke | curl after worker up | none | disposable compose | 200 only with heartbeat | see smoke evidence |
| Auth / RBAC | login + RLS fail-closed | `test_auth_rls_postgres.py` | owner login | seed/test user | test tenant | 401 without token | CI |
| Jobs / worker | enqueue and heartbeat | live ARQ CI | one task | none | `LLM_MOCK=1` | task completes | CI |
| MCP | remote gateway; API stays up if MCP down | isolation tests | list servers | grants | mock/stdio allowlist | API `/livez` after MCP stop | unit; live kill NOT RUN here |
| Artifacts | create/download | structural tests | one artifact | owner | no customer files | download matches | CI subset |
| Integrations | draft PR only after approval | connector unit | sandbox GitHub | sandbox token later | no real merge | draft only | not live in this kit |
| Audit | login/write audit rows | auth tests | inspect audit | owner | test hub | row present | CI subset |
| Notifications | documented channels | unit | sandbox only | later | no mass send | no real blast | NOT RUN |
| Local Runtime | loopback manager | local-ai CI | Local AI Manager | none | no model download required | UI opens; runtime may be absent | Prompt 07 smoke |
| IDE extension | VSIX install/activate | packaging CI | isolated VS Code profile | local test Hub | sqlite/dev API | diagnostics ok | Prompt 07 |
| Install / update | `/readyz` after compose | install script + smoke | staging later | deploy account later | disposable | `/readyz` ok | CI compose smoke PASS on `9b51956`; local Compose smoke NOT RUN |
| Backup / restore | dump + drill | CI restore drill | staging restore later | backup key escrow | disposable | drill PASS; full schema restore not claimed | CI marker drill |
| Failure recovery | Redis stop → `/readyz` 503; `/livez` 200 | readyz tests | stop Redis on staging | none | staging | fail closed | unit |

Production deployment and Prompt 09 remain out of scope until separately authorized.
