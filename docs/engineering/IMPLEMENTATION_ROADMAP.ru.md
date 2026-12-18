# Дорожная карта реализации

**Дата аудита:** 2026-12-18  
**Правило:** без массового переписывания; characterization-тесты перед splits; без фальшивого успеха.

Фазы зависят от предыдущих gates. Приоритет отражает аудит P0–P3.

---

## P0 — Безопасность и проверяемость (начать здесь)

| ID | Работа | Зависит | Критерии выхода |
|----|------|---------|---------------|
| P0.1 | RLS fail-closed + worker/`get_db` всегда выставляют `app.hub_id` | — | Postgres-тесты: незаданный GUC → empty/deny; заданный GUC → scoped |
| P0.2 | Characterization-тесты для `POST /api/v1/chat` (ask/agent, tool deny, budget 402) | — | Замороженное golden-поведение до splits chat.py |
| P0.3 | Честность capability matrix: CI job для vscode `tsc`; документировать, чего CI не запускает | — | QUALITY_BASELINE обновлён; extension компилируется в CI |
| P0.4 | Risk class `local_run`: approval или путь argv allowlist; scrub env | P0.2 | Policy-тесты deny free shell без approval |
| P0.5 | Выровнять backup/restore scripts + ops docs | — | Один документированный путь restore, dry-runnable |

**Следующий технический этап после этого аудита:** **P0.1 + P0.2** (RLS + chat characterization). Не начинать MCP-in-chat или переписывание doc renderer, пока это не залито.

---

## P1 — Основные продуктовые плоскости

| ID | Работа | Зависит | Критерии выхода |
|----|------|---------|---------------|
| P1.1 | Скелет Tool Execution Plane (registry + risk + audit), оборачивающий существующие native tools | P0.2 | Native tools зарегистрированы; chat использует registry без смены поведения |
| P1.2 | MCP SDK v2 + chat inject (memory/stdio/http) | ADR-003 | **Залитый baseline:** discover→grant→chat tool call (см. `tests/test_mcp_chat_loop.py`); осталось: long-lived session pool, OAuth 2.1 UX, sandbox worker |
| P1.3 | ~~Split `doc_tool` / typed schema~~ → `artifact_factory` (ADR-006) | — | Держать golden зелёным; убрать legacy OOXML (TD-007) |
| P1.4 | LO PDF/thumbnail QA job + понизить call-count gates | P1.3 | `pytest -m libreoffice` в CI image с soffice |
| P1.5 | VS Code: извлечь webview assets; Markdown sanitize; sync EXT_VERSION | P0.3 | Sidebar рендерит fenced code; version из одного источника |
| P1.6 | Удалить `_monolith_snapshot.py` после import proof | P0.2 | Меньше дерево; CI зелёный |
| P1.7 | Извлечь модуль chat orchestration (phase runner + gates) за фасадом | P0.2, P1.1 | Счётчик строк chat.py ↓ без поломки API |

---

## P2 — Skills, tasks, глубина ops

| ID | Работа | Зависит | Критерии выхода |
|----|------|---------|---------------|
| P2.1 | Skill manifests enforced при load; trust/provenance fields | — | Невалидный skill отклонён |
| P2.2 | Исправить маппинг agent→skill id; тест согласованности каталога | P2.1 | Нет dangling skill ids |
| P2.3 | Реальные multitask handlers beyond echo; worker extract_memory или удалить | P0 | Product capabilities совпадают |
| P2.4 | Audit read API (role-gated) + заметка retention | P0.1 | Owner может листать недавние действия |
| P2.5 | Secrets: убрать stub «test» или реализовать реальный probe | — | Нет fake OK |
| P2.6 | Bot/extension smoke tests в CI | P0.3 | Минимальные зелёные jobs |

---

## P3 — Автономия и запуск

| ID | Работа | Зависит | Критерии выхода |
|----|------|---------|---------------|
| P3.1 | Risk class production change + approvals + post-action verify | P0.4, P1.1 | Нет неограниченных 24/7 remediations |
| P3.2 | Streaming chat (API + VS Code) | P1.5 | Product flag → ready когда доказано |
| P3.3 | Integration/Event plane (webhooks) | P1.1 | Idempotent ingest |
| P3.4 | Launch packaging / публичный narrative | честность доков | Совпадает с QUALITY_BASELINE |

---

## Явно отложено

Temporal, Kafka, Kubernetes, SSO/MFA, payments, semantic index v1, сотни community skills без review — пока не выполнены критерии выхода P0–P1 и не появилась измеренная потребность.

---

## Минимальный value E2E (доказательство продукта)

1. VS Code Agent + bridge online → `local_grep` + небольшой `local_apply_patch` + ясность review UX.  
2. Тот же continuum виден в Web.  
3. Строка Usage инкрементируется.  

Отслеживать как приёмку «platform useful» до visual PPTX QA или MCP-in-chat GA.