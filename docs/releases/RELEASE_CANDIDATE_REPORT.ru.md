# Отчёт release candidate — AI-HUB Platform + AI-HUB IDE

| Поле | Значение |
|-------|--------|
| Дата (UTC) | 2026-12-18 |
| Platform HEAD | `5bcda4b7064991acb58e0a20a3ca3b636b39374f` (`main`) |
| IDE HEAD | `749ee58a0200de9c64b9f18c2ee611502eaf26c5` (`main`) |
| Product | `0.2.0-pilot` (`/api/v1/product/capabilities`) |
| Extension | `0.5.3` (AI-HUB-IDE `extensions/ai-hub`) |
| Code-OSS pin | `1.107.1` / `994fd12f8d3a5aa16f17d42c041e5809167e845a` |
| Environment | Доказательства с Windows host + GitHub Actions CI; `LLM_MOCK` для большинства unit paths |
| Recommendation | **`READY_FOR_LIMITED_BETA`** |

**Не используется:** `PRODUCTION_READY` / unqualified GA. Staging digests, backup/restore drills, Electron IDE installers и multi-hub Postgres RLS fail-closed **не** доказаны на customer infrastructure.

---

## Финальная рекомендация

### `READY_FOR_LIMITED_BETA`

**Допустимо:** single-hub (или dedicated DB на hub) пилоты; mock/configured LLM; bundled AI-HUB extension; потребление галереи Open VSX; unsigned IDE overlay артефакты **preview**; операторы по документированным runbooks.

**Не допустимо без закрытия blockers в [SECURITY_FINDINGS.ru.md](SECURITY_FINDINGS.ru.md) / [KNOWN_LIMITATIONS.ru.md](KNOWN_LIMITATIONS.ru.md):**

- Shared multi-hub Postgres без remediation RLS fail-closed
- Маркетинг «enterprise GA / MCP-GA / visual-QA-GA»
- Stable signed IDE Electron installers (credentials + smoke отсутствуют)
- Опора на backup/restore без завершённого drill на целевой топологии
- Production STDIO MCP на host без container sandbox (policy уже fail-closed; не ослаблять)

Promote в **`READY_FOR_INTERNAL_PRODUCTION`** только после: restore drill PASS, staging immutable digest deploy PASS, rollback rehearsal PASS и явного решения по топологии RLS.

---

## Матрица gates

Легенда: **PASS** / **FAIL** / **BLOCKED** / **NOT RUN** · Blocker: **P0** release-blocker · **P1** high · **P2** medium · **P3** low · **—** none

| # | Gate | Status | Evidence | Command | Report / artifact | Owner | Blocker |
|---|------|--------|----------|---------|-------------------|-------|---------|
| 1 | Clean checkout → deps → lint/typecheck/tests | **PASS** | Ruff clean; pytest **291 passed, 2 skipped** (~90s); arch check OK; IDE extension **26** + update **9** tests | `ruff check apps packages`; `python -m pytest -q`; `python scripts/check_architecture.py`; IDE `npm test` / `npm run test:update` | This report; CI history | Platform / IDE | — |
| 2 | Clean local Compose start | **NOT RUN** | `docker compose … config` **EXIT 0**; полный `up` + smoke не выполнен в этом RC | `docker compose -f deploy/docker/docker-compose.yml config --quiet` | [OPERATIONS_HANDOVER.ru.md](OPERATIONS_HANDOVER.ru.md) | Ops | P2 до drill |
| 3 | Fresh database migration | **NOT RUN** | Migrate job + `AIHUB_AUTO_MIGRATE=0` документированы; empty-Postgres apply в этой сессии нет | `./deploy/scripts/migrate.sh` (staging) | [MIGRATIONS.md](../operations/MIGRATIONS.md) | Ops | P2 |
| 4 | Tenant/project isolation negative tests | **PASS*** | Hub/project grant + tenancy unit tests зелёные (**90** subset incl. tenancy/MCP) | `pytest tests/test_tenancy_leak.py tests/test_mcp_authz_grants.py -q` | [SECURITY_FINDINGS.ru.md](SECURITY_FINDINGS.ru.md) SF-01 | Security | *P0 если shared multi-hub PG |
| 5 | MCP security regression | **PASS** | Authz, outbound/SSRF pin, STDIO sandbox unit suite | `pytest tests/test_mcp_*.py tests/test_outbound_policy.py -q` | docs/security/* | MCP | — |
| 6 | Sandbox escape / resource limits | **PASS** (unit) / **NOT RUN** (host escape) | Fail-closed production profile + adapter tests; нет adversarial container breakout lab | `pytest tests/test_mcp_stdio_sandbox.py tests/test_sandbox_policy.py -q` | MCP_STDIO_SANDBOX.ru.md | MCP | P1 residual misconfig |
| 7 | MCP failure/cancel/restart recovery | **PASS** | Runtime lifecycle tests | `pytest tests/test_mcp_runtime_lifecycle.py -q` | MCP_OPERATIONS.md | MCP | — |
| 8 | Long-running jobs after worker kill | **PASS** (unit) / **NOT RUN** (compose kill) | Claim/lease/durable fault tests | `pytest tests/test_jobs_durable_faults.py tests/test_claim_recovery.py tests/test_task_recovery.py -q` | JOBS_AND_RECOVERY.md | Worker | P2 |
| 9 | Artifact golden + visual QA score | **PASS** (structural) / **NOT RUN** (LibreOffice visual) | Visual QA tests; `@libreoffice` **1 skipped** | `pytest tests/test_artifact_visual_qa.py tests/test_artifact_factory.py -q`; `pytest -m libreoffice` | RENDERING_AND_VISUAL_QA.md | Artifacts | P2 |
| 10 | Skills execution eval suite | **PASS** | Execution vs selection scores в unit suite; sample report | `pytest tests/test_skills_execution_evals.py tests/test_skills_platform.py -q` | SAMPLE_EVALUATION_REPORT.md | Skills | — |
| 11 | API/worker load smoke | **NOT RUN** | Только performance baseline doc | Staging k6/hey per PERFORMANCE_BASELINE | PERFORMANCE_BASELINE.md | SRE | P2 |
| 12 | Backup → clean restore → smoke | **NOT RUN** | Скрипты + checksum path есть; **drill not run** | `backup.sh` / `restore_drill.sh` | UPGRADE_AND_ROLLBACK.md | Ops | **P0** for internal prod |
| 13 | Staging deploy immutable digests | **NOT RUN** | Release workflow/checklist есть; staging digest promote в этом RC нет | Release workflow + compose digest pin | RELEASE_CHECKLIST.md | Ops | **P0** for internal prod |
| 14 | Rollback / forward-fix rehearsal | **NOT RUN** | Документировано; не отработано | UPGRADE_AND_ROLLBACK.md | same | Ops | P1 |
| 15 | IDE install / upgrade / Platform connect / gallery | **PASS** (CI overlay+gallery) / **NOT RUN** (Electron UX) | Overlay matrix CI green; Marketplace отсутствует; Open VSX **publish** не сделан | IDE CI + `node scripts/check-gallery.mjs` | AI-HUB-IDE docs/* | IDE | P2 unsigned; P3 OVSX publish |
| 16 | License / SBOM / provenance / signature | **PASS** (inventory+SBOM+notices) / **BLOCKED** (stable signed IDE) | Extension CycloneDX; Platform release SBOM/Trivy path; IDE Ed25519 verify tests; нет `UPDATE_SIGNING_KEY_PEM` | IDE `generate-extension-sbom.mjs`; `npm run test:update` | ThirdPartyNotices; channels/* | Compliance | P1 stable signing |

\*App-layer isolation **PASS**; Postgres RLS NULL-bypass остаётся **P0** на shared multi-hub DB — см. SF-01.

---

## Снимок доказательств (эта сессия)

| Check | Result |
|-------|--------|
| Platform `ruff check apps packages` | All checks passed |
| Platform `pytest -q` | 291 passed, 2 skipped |
| `scripts/check_architecture.py` | architecture OK |
| Gate subset pytest | 90 passed, 1 skipped |
| `docker compose … config` | EXIT 0 |
| `pytest -m libreoffice` | 1 skipped |
| IDE gallery + patch surface | OK |
| IDE update/channel tests | 9 passed |
| IDE extension tests | 26 passed |
| IDE CI / Overlay build | [CI](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50372083541) · [Overlay](https://github.com/Ruvik1001/AI-HUB-IDE/actions/runs/50372083598) success |
| Platform recent CI | success на docs push `5bcda4b` (ранее) |

---

## Сопутствующие документы

| Doc | Purpose |
|-----|---------|
| [SECURITY_FINDINGS.ru.md](SECURITY_FINDINGS.ru.md) | Findings + risk acceptance |
| [KNOWN_LIMITATIONS.ru.md](KNOWN_LIMITATIONS.ru.md) | Честные продуктовые лимиты |
| [OPERATIONS_HANDOVER.ru.md](OPERATIONS_HANDOVER.ru.md) | Индекс runbook для операторов RC |
| [COMPATIBILITY_MATRIX.ru.md](COMPATIBILITY_MATRIX.ru.md) | Platform ↔ clients ↔ IDE |

Ранний narrative acceptance: [docs/engineering/FINAL_ACCEPTANCE.md](../engineering/FINAL_ACCEPTANCE.md) (E2E theater scorecard) — по-прежнему валиден как исторический; **этот RC report авторитетен для Prompt 15**.