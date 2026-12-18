# Находки по безопасности — RC 2026-12-18

Источники: live pytest в этой сессии, [RISK_REGISTER.md](../audit/RISK_REGISTER.md), проверки IDE gallery/signing. Severity: **Critical / High / Medium / Low**.

## Сводка

| ID | Severity | Статус | Влияние на релиз |
|----|----------|--------|----------------|
| SF-01 | High (Critical на shared multi-hub PG) | **Closed (code)** — residual misconfig | Shared multi-tenant unsupported; dedicated hardened |
| SF-02 | Medium | Accepted (limited beta) | Документируйте топологию; без host STDIO в prod |
| SF-03 | Medium | Open (tooling; live drill NOT RUN) | Блокирует durability SLA до PASS restore |
| SF-04 | Medium | Accepted | IDE stable signing отсутствует — только preview |
| SF-05 | Low | Accepted | Расширение Open VSX не опубликовано |
| SF-06 | Low | Accepted | LibreOffice visual QA не в default CI |
| SF-07 | Medium | Mitigated in code | SSRF/rebind residual на edge — держите egress ACL |
| SF-08 | Low | Accepted | Load/chaos NOT RUN |

Prompt **02**: SF-01 закрыт в коде для dedicated topology. Shared multi-tenant остаётся unsupported. Открытых **P0 data-isolation** для поддерживаемого пути нет.

---

## SF-01 — Postgres RLS fail-open, когда `app.hub_id` не задан

| Поле | Значение |
|-------|--------|
| Severity | **High** — **Closed in code** (`0008`/`0009`, preflight, dedicated default) |
| Доказательства | Fail-closed RLS; `aihub_app`; CI `test_rls_postgres`; `diagnose_db_tenancy.py` |
| Residual | Superuser DSN на runtime всё ещё обходит RLS — preflight отказывает в production |
| Owner | Platform data / security |
| Deadline | n/a (закрыто для supported topology) |
| Risk acceptance | Shared multi-tenant **unsupported** |

## SF-02 — STDIO MCP на host

| Поле | Значение |
|-------|--------|
| Severity | Medium (High, если операторы отключают sandbox) |
| Доказательства | Production profile fail-closed к container sandbox (`docs/security/MCP_STDIO_SANDBOX.ru.md`); unit tests PASS |
| Mitigation | Не задавайте trusted-host overrides в production; pin sandbox image; без docker.sock mounts для hub API |
| Owner | MCP / Ops |
| Deadline | Постоянно |
| Risk acceptance | **Accepted** с deploy checklist |

## SF-03 — Backup/restore не отработан на целевой топологии

| Поле | Значение |
|-------|--------|
| Severity | Medium (**блокирует durability SLA**) |
| Доказательства | Prompt 03 harness; `RESTORE_DRILL_EVIDENCE.md` = **NOT RUN** на audit host |
| Mitigation | CI/staging restore_drill PASS до durability claims |
| Owner | Ops |
| Deadline | До internal production |
| Risk acceptance | Limited beta OK; backup **не** production-ready |

## SF-04 — Подпись обновлений IDE / Electron code signing

| Поле | Значение |
|-------|--------|
| Severity | Medium |
| Доказательства | Ed25519 verify tests PASS; `UPDATE_SIGNING_KEY_PEM` отсутствует → только unsigned-preview; Electron installer **не заявлен** |
| Mitigation | Поставляйте overlay preview; запретите канал `stable` без ключа; без misuse trademark (disclaimer в product.json) |
| Owner | IDE |
| Deadline | До рекламы stable IDE binaries |
| Risk acceptance | **Accepted for limited beta** |

## SF-05 — Расширение AI-HUB не на Open VSX

| Поле | Значение |
|-------|--------|
| Severity | Low |
| Доказательства | Publishing doc с gate на PAT; gallery указывает на Open VSX; endpoints Marketplace отсутствуют (`check-gallery` OK) |
| Mitigation | Bundle first-party extension в IDE; только allowlist |
| Owner | IDE |
| Deadline | Когда готова publisher identity |
| Risk acceptance | **Accepted** |

## SF-06 — Visual QA без LibreOffice в CI

| Поле | Значение |
|-------|--------|
| Severity | Low |
| Доказательства | `pytest -m libreoffice` → skipped |
| Mitigation | Структурный OOXML QA в default suite; не заявляйте pixel-perfect GA |
| Owner | Artifacts |
| Deadline | Опциональный staging job |
| Risk acceptance | **Accepted** |

## SF-07 — Outbound SSRF residual

| Поле | Значение |
|-------|--------|
| Severity | Medium residual |
| Доказательства | Pin-IP transport + policy tests PASS; edge ACL всё ещё рекомендуется |
| Mitigation | Egress firewall по OUTBOUND_NETWORK_POLICY.ru.md |
| Owner | Security / Ops |
| Risk acceptance | **Accepted** с network controls |

## SF-08 — Load и process-kill chaos

| Поле | Значение |
|-------|--------|
| Severity | Low–Medium |
| Доказательства | Unit recovery PASS; compose worker-kill / load smoke **NOT RUN** |
| Mitigation | Без заявлений о capacity; только single-node beta |
| Owner | SRE |
| Risk acceptance | **Accepted for limited beta** |

---

## Проверка blocker policy

| Пункт policy | Вердикт |
|-------------|---------|
| Critical/High exploitable authz или sandbox issue | Critical в suite не продемонстрирован; SF-01 High conditional |
| Cross-tenant/project data leak | App tests PASS; SF-01 residual на уровне БД |
| Secrets exposure | Новых находок в этом RC нет; SecretStorage + redaction paths есть |
| Production STDIO без isolation | Fail-closed по умолчанию — не отключать |
| Unbounded production auto-remediation | Ops path требует approval ceilings — без изменений в этом RC |
| Потеря/дублирование non-idempotent job side effects | Unit coverage PASS; chaos NOT RUN |
| Непроверенный backup/restore | **Open** — блокирует internal prod |
| Недоверенный update/extension source | Marketplace запрещён; unsigned IDE preview явно |
| Unlicensed / trademark misuse | Notices + branding disclaimer есть |
| Отсутствие rollback/incident procedures | Docs есть; rehearsal NOT RUN |

**Итог:** limited beta OK с ограничением топологии SF-01; **не** internal production, пока не закрыты SF-01 (если shared PG), SF-03 и gates staging digest.