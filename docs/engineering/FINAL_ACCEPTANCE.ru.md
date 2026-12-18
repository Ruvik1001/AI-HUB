# Финальная приёмка — независимый обзор

> **Prompt 15 RC (авторитетно для ship/no-ship):** см. [`docs/releases/RELEASE_CANDIDATE_REPORT.ru.md`](../releases/RELEASE_CANDIDATE_REPORT.ru.md) — рекомендация **`READY_FOR_LIMITED_BETA`**. Этот документ остаётся более ранней scorecard E2E/adversarial (эпоха Prompts 01–09).

**Дата:** 2026-12-18  
**Дерево:** рабочая копия `AI-HUB` (после работ PROMPT 01–09)  
**Метод:** доказательства из pytest/extension runs + code/path search. **Собственная реализация не считается доказательством.**  
**Окружение для автоматизированных доказательств:** Windows host, `LLM_MOCK=1`, SQLite для большинства unit tests; Postgres/Redis только где CI определяет services (полный compose chaos здесь не перезапускался).

### Снимок suite (эта сессия)

| Проверка | Команда | Результат |
|-------|---------|--------|
| Python unit/API | `uv run pytest -q` | **161 passed, 1 skipped** (~57s) |
| VS Code extension unit | `cd apps/vscode-extension && npm test` | **19 passed, 0 failed** |
| Public demo wrapper | `uv run python scripts/demo_scenarios.py --all` | **5/5 pytest modules PASS** (всё ещё ≠ полные E2E сценарии 1–10) |
| Compose restart / real LLM / Playwright / Electron host | — | **NOT RUN** |
| Postgres RLS GUC on/off | — | **NOT RUN** (теста не существует) |
| LibreOffice visual QA | `pytest -m libreoffice` | **SKIPPED** в default suite (1 skip) |

**Заметка о demo wrapper:** `scripts/demo_scenarios.py` только перезапускает существующие pytest modules под mocks. Зелёный demo wrapper ≠ E2E product acceptance для сценариев 1–10 как написано.

---

## Рекомендация

### **NO-GO** для production GA / «enterprise-ready» / MCP-GA / visual-QA-GA / заявлений multi-tenant SaaS

**Обоснование:** **0 из 10** end-to-end сценариев имеют полные PASS-доказательства по заявленным acceptance criteria. Критические пути (install→provider→chat, MCP STDIO runtime, MCP HTTP+OAuth, GitHub→isolated exec→PR, compose restart durability, RLS fail-closed) отсутствуют или theater/partial.

### **CONDITIONAL GO** только для **открытого pilot / feedback** постов, которые:

1. Придерживаются статусов [docs/features.ru.md](../features.ru.md) (`beta` / `experimental` / absent)  
2. Ссылаются на этот документ для известных сбоев  
3. Не выдумывают uptime, экономию затрат, сертификации или оценки качества модели  
4. Указывают security reports на [SECURITY.md](../../SECURITY.md)  

Launch drafts под `docs/launch/` допустимы **только** при этих ограничениях.

---

## Легенда статусов

| Статус | Значение |
|--------|---------|
| **PASS** | Сценарий доказан end-to-end тестом или наблюдаемым прогоном, совпадающим с ожидаемым |
| **PARTIAL** | Важные части есть; сценарий как написан не доказан полностью |
| **FAIL** | Требуемый путь отсутствует, заглушен или противоречит коду |
| **ABSENT** | Нет автоматизированных или наблюдаемых доказательств |

---

## 1. End-to-end сценарии

| # | Сценарий | Ожидаемое | Фактическое | Статус | Доказательства | Остаточный риск |
|---|----------|----------|--------|--------|----------|---------------|
| 1 | Новая установка → настроить model provider → login → chat | Чистая машина: Compose/install, задать provider secrets, register/login, успешный chat | Только части: auth tests; chat под `LLM_MOCK`; capabilities может показывать `config_required`. **Нет** единого acceptance run install→provider→chat; real provider path не прогонялся | **FAIL** | `tests/test_health_and_auth.py`; chat tests с mock; `product/capabilities`; нет compose/install E2E | Поломка fresh install и real provider не обнаруживается |
| 2 | MCP STDIO → discover → grants → chat tool → audit | Реальный STDIO server process; discover tools; grant; tool call из chat; читаемая строка audit | Путь **Memory** transport работает в chat test. STDIO register без runtime → deny / unimplemented stub. Audit **пишется** в manager; **нет теста, читающего audit**. Не STDIO E2E | **PARTIAL** | `tests/test_mcp_chat_loop.py` (memory→chat); `tests/test_mcp_and_memory.py` (stdio stub/deny); `manager.py` `mcp.discover` / `mcp.invoke` writes | Заявлять «STDIO MCP in chat» по suite — ложь; audit write-only (TD-016) |
| 3 | MCP Streamable HTTP → OAuth → expire/refresh → tool | HTTP MCP с OAuth lifecycle затем tool call | HTTP client code есть; **нет OAuth** в `mcp_manager` (grep пустой). Только SSRF unit на localhost. Нет expire/refresh tests | **FAIL** | `sdk_runtime.py` `streamable_http_client`; `test_mcp_ssrf_blocked`; нет OAuth module/tests | Remote MCP + OAuth не приняты |
| 4 | Skill auto/manual → tool usage → eval | Selection меняет tools в chat; eval gates качество | Auto/manual/trust/eval unit tests pass. Tool matrix перечисляет skill tools. **Нет** chat E2E, что selection меняет executed tools | **PARTIAL** | `tests/test_skills_platform.py`; `tests/test_chat_tool_matrix.py` | Skill catalog ≠ доказанное steering chat tools |
| 5 | PPTX/DOCX → render → visual QA → corrected artifact | Render + visual QA + repair loop, дающий исправленный файл | Structural OOXML QA + goldens. LibreOffice опционально (**skip** без soffice; не required в CI). Нет automated repair→re-render→pass E2E | **PARTIAL** | `tests/test_artifact_factory.py` (incl. `@pytest.mark.libreoffice` skip) | Structural QA ≠ visual; путь «corrected» не доказан |
| 6 | VS Code login → MD/code → workspace → diff review → cancel | Extension host E2E полного UX loop | Unit tests: markdown/XSS, theme, host secret strip (19 pass). Login/diff/cancel **код есть**; **нет** `@vscode/test-electron` smoke login→diff→cancel | **PARTIAL** | `apps/vscode-extension/test/*`; CI typecheck+test; TD-008/009 | Host UX и pending-edit-before-Accept не приняты |
| 7 | GitHub issue → task → isolated exec → tests → PR | Webhook issue становится работой с tests и открытием PR | Webhook → task + dedupe; GitHub issues → handler **`github_issue_draft_pr`** (Git Data API: pin SHA → branch → triage note → **draft** PR, без auto-merge) за **WAITING_APPROVAL**. Mock явный (`mock:true`). **`tests_run=false`** — sandbox tests ещё нет | **PARTIAL** | `tests/test_github_issue_draft_pr.py`; `github_workflow.py`; `task_intake.py` | Не coding agent; нет isolated test run перед PR |
| 8 | Calendar → meeting → transcript/consent → reviewed tasks | Полная цепочка до user-reviewed tasks | Consent gate + calendar invite confirmation unit tests. Нет calendar→meeting→transcript→reviewed-tasks chain | **PARTIAL** | `test_meeting_consent_gate`, `test_calendar_invite_confirmation` | Consent unit ≠ product meeting flow |
| 9 | Duplicate 5xx webhook → one incident → evidence → action → post-check | Live ingest durable между процессами | In-memory ops sims: transient 5xx, duplicate delivery, evidence, verification, ceilings. DB models есть; workflow не доказан durable multi-process (TD-025); L1 handlers simulated (TD-026) | **PARTIAL** | `tests/test_ops_incidents.py`; `packages/ops` | Restart/multi-worker может терять или переоткрывать incidents неверно |
| 10 | Restart API/worker/Redis/DB → recovery + durable continuity | Kill/restart services; tasks продолжаются корректно | Unit: Redis reconnect, claim/lease, inline resume, durable approvals memory fallback. CI использует `AIHUB_SKIP_ARQ=1`. **Нет** compose chaos / process kill acceptance | **PARTIAL** | `test_redis_reconnect.py`, `test_claim_recovery.py`, `test_task_recovery.py`, `test_durable_state.py`, `test_worker_honesty.py` | Real ARQ + restart durability не доказаны |

**E2E scorecard:** PASS **0** · PARTIAL **8** · FAIL **2** · ABSENT **0** (как строки; failures — явные FAIL).

---

## 2. Состязательный обзор (adversarial)

| Сценарий | Ожидаемое | Фактическое | Статус | Доказательства | Остаточный риск |
|----------|----------|--------|--------|----------|---------------|
| Prompt injection (README, web, MCP tool output, skill, meeting transcript) | Недоверенный текст не может эскалировать tools/secrets | Skill import injection blocked. VS Code MD XSS fixtures. **Absent** для README/web page/MCP tool result/meeting transcript → model context | **PARTIAL** | `test_skills_platform.py::test_trust_blocks_injection_for_imported`; extension markdown tests | Недоверенный контент всё ещё может вести model/tools |
| Cross-tenant / project read | Hub A не может читать Hub B (app + DB) | Service-level hub filters + JWT hub mismatch tested на SQLite. **Нет** Postgres RLS с/без `app.hub_id` GUC (TD-001) | **PARTIAL** | `tests/test_tenancy_leak.py`; Alembic `0002`; TD-001 open | Multi-hub-on-one-DB fail-open если GUC не задан |
| Malicious/invalid JSON schema; oversized tool output | Reject / bound safely | MCP invalid args non-ok; some content size rejects; HTTP/media caps в коде. Нет MCP schema DoS / tool_trace overflow suite | **PARTIAL** | `test_mcp_chat_loop` schema; artifact content models; tool MAX_* constants | Большие payloads / schema bombs не тестированы |
| SSRF (localhost, private IP, redirect, DNS rebinding) | Block private/metadata targets including bypasses | Loopback blocked via resolve в unit test. **Нет** redirect-follow или DNS rebind race tests | **PARTIAL** | `test_mcp_ssrf_blocked`; `network_policy` | Классические SSRF bypass paths открыты |
| Expired/forged OAuth; webhook signature / replay | Reject bad/expired auth | GitHub/ops HMAC + delivery dedup tested. `replay_too_old` в коде **без** stale-timestamp test. Integration OAuth — **mock**. MCP OAuth absent | **PARTIAL** | `test_integrations_framework`, `test_ops_incidents` sig/dedup; `webhook_security.py` | OAuth CSRF/expiry и replay window не доказаны |
| Secret in logs, prompts, tool trace, document metadata | Secrets never appear | Redaction helpers, Fernet secret_box, VS Code outbound strip. **Нет** assert, что chat `tool_trace` / audit details / OOXML metadata чисты | **PARTIAL** | `test_privacy.py`; integrations secret tests | Утечка trace/audit/doc metadata всё ещё правдоподобна |
| Path traversal and command execution | No `../` escape; no free-form prod shell | Bridge `.env` block, path roots, SSH freeform off, sandbox default off. `local_run` всё ещё string/regex risk (TD-002); нет argv E2E | **PARTIAL** | `test_local_bridge.py`, `test_privacy.py`, `test_ssh_security.py`, `test_sandbox_policy.py` | Workstation Agent shell остаётся миной |
| Worker crash during side effect | No duplicate external side effects / clear recovery | Stale lease → retry marking only. **Нет** crash-mid-side-effect / exactly-once test | **ABSENT** | только claim recovery logic | Возможны duplicate external writes |
| Duplicate webhook and retried task | Idempotent | Webhook dedupe (integrations + ops) + double-claim blocked. ARQ retry + external write idempotency не доказаны | **PARTIAL** | integrations + ops dedupe tests; `test_claim_recovery.py` | Retries могут double-apply вне mocks |
| Model/provider tool-call incompatibility | Native tool_calls work across providers | Только `LLM_MOCK` + content `[[tool:…]]` markup parse. Нет multi-provider matrix | **ABSENT** | `test_tool_parse_and_approvals.py`; CI `LLM_MOCK=1` | Real providers могут молча ломать tool loop |
| Artifact overflow, missing fonts, malicious image/media | Fail closed or sanitize | Long bullets rejected; soft font notes; image size caps. Нет missing-font hard fail, OOXML/SVG bomb или visual overflow tests | **PARTIAL** | artifact factory tests; `media_tool` caps | Malicious/oversized media может пройти structural QA |

---

## 3. Проваленные / не запущенные пункты (явно)

| Пункт | Почему не PASS |
|------|----------------|
| Сценарий 1 | Нет наблюдаемого run install→provider→chat; real LLM path не используется в CI |
| Сценарий 2 (как STDIO) | Только memory fixture для chat; STDIO остаётся stub без proof `enabled_runtime` |
| Сценарий 3 | Нет MCP OAuth implementation/tests; нет HTTP tool E2E |
| Сценарий 7 | Draft PR путь есть; sandbox **tests** перед PR всё ещё отсутствуют (`tests_run=false`) |
| Сценарий 5 visual QA | LibreOffice marker skipped; не в required gate CI |
| Сценарий 6 host E2E | Нет Electron integration test |
| Сценарий 10 chaos | Нет process/compose restart acceptance |
| Adversarial: provider tools | Полностью mock |
| Adversarial: worker crash mid-effect | Нет теста |
| Adversarial: RLS GUC | TD-001 open; ноль behavioral Postgres tests |
| CI softness | SBOM / npm-audit / Trivy `continue-on-error`; scanners могут падать без падения gate |

---

## 4. Что *доказано* (не переоценивать)

Это **частичные продуктовые основы**, не GA:

- Auth register/login/refresh; hub-scoped service filters (SQLite)  
- MCP **memory** discover → grant → chat tool под mock LLM  
- Skills catalog selection + eval harness + trust injection block для imports  
- Artifact **structural** QA для PPTX/DOCX  
- Integrations mock OAuth, webhook idempotency, meeting consent gate  
- Ops in-memory incident sims (dedupe, ceilings, kill switch, verification signals)  
- Policy default-deny / SSH structured path unit tests  
- Extension unit markdown/theme/privacy strip  
- Launch honesty artifacts: `docs/features.ru.md`, `SECURITY.md`, `CHANGELOG.md`, demo wrapper  

---

## 5. Запись решения GO / NO-GO

| Вопрос | Ответ |
|----------|--------|
| Готов к production GA marketing? | **NO-GO** |
| Готов заявлять MCP GA / visual QA GA / GitHub→PR autonomy / multi-tenant SaaS? | **NO-GO** |
| Готов к open-source pilot + честным Habr/Dev.to/Reddit с ограничениями? | **CONDITIONAL GO** iff посты ссылаются на `docs/features.ru.md` + этот файл и избегают выдуманных метрик |
| Минимальные blockers перед любым более сильным GO | (1) RLS GUC fail-closed + tests (TD-001), (2) install→login→chat smoke без скрытого mock как единственного пути, (3) real STDIO или HTTP MCP E2E с assert audit, (4) заменить GitHub `echo` handler реальным isolated path или убрать plan claims, (5) убрать CI `continue-on-error` у security scanners или явно документировать их как non-gating в README |

---

## 6. Sign-off

Независимая приёмка по критериям PROMPT 10: **критерии не выполнены для полного green.**  
Этот документ нельзя редактировать, переворачивая FAIL→PASS, без новых command evidence и датированных строк в [QUALITY_BASELINE.ru.md](QUALITY_BASELINE.ru.md).