# Реестр технического долга

**Дата аудита:** 2026-12-18  
Серьёзность: `P0` блокер / security-critical · `P1` корректность продукта · `P2` сопровождаемость · `P3` полировка.

| ID | Sev | Проблема | Влияние | Направление исправления | Нужные тесты |
|----|-----|---------|--------|---------------|--------------|
| TD-001 | P0 | Worker / неаутентифицированные DB-сессии могут не выставлять `app.hub_id`, пока RLS разрешает все строки при незаданном GUC | Видимость между hub / stale recovery сканирует все hub при multi-hub DB | Всегда выставлять GUC в worker и всех session factories; ужесточить RLS policy; fail closed если не задан | Postgres RLS-тесты с/без GUC |
| TD-002 | P0 | `local_run` = shell string + regex deny; копирует process env | Произвольное выполнение команд на ПК пользователя для режимов Agent | Операции на argv, разделение capability, sandbox/worktree, approval для exec, scrub env | Integration-тесты extension + policy |
| TD-003 | P1 | MCP не в tool loop чата | Ожидание «MCP product» vs только REST | Tool registry + discovery → schema → ModelRouter tools → server-side grant re-check | Contract-тесты list/call + chat с mock STDIO |
| TD-004 | P1 | Ручной MCP STDIO (без официального SDK); process-per-call; риск stderr PIPE | Хрупкий runtime; будущий drift протокола | Оценить MCP Python SDK (сначала v2 migration guide); жизненный цикл сессии | STDIO e2e против reference server |
| TD-005 | P2 | Гейты по числу вызовов всё ещё промежуточные рядом с factory QA | Слабые деки, если модель игнорирует repair_hints | Держать structural QA обязательной; LO PDF job в CI; понизить count gates когда LO зелёный | job `pytest -m libreoffice` |
| TD-006 | P1 | `chat.py` всё ещё тяжёл по orchestration (~1300 после extract mode/matrix) | Высокий риск регрессий | Далее: tool_exec loop, planner/worker phases, reply finalize | `test_chat_session_mode` + `test_chat_tool_matrix`; расширить char. `/chat` |
| TD-007 | P2 | `doc_tool.py` всё ещё держит legacy OOXML + tool facade | Два пути, пока legacy не убран | Удалить hand OOXML при доказанном golden parity; тонкий адаптер `doc_create` | `AIHUB_ARTIFACT_LEGACY` off в CI |
| TD-008 | P2 | Тонкие тесты extension host / visual snapshot | Регрессии в activate/bridge | Добавить smoke `@vscode/test-electron` + theme snapshots | CI job на win/linux |
| TD-009 | P1 | Pending edits пишут до Accept | Вводящий в заблуждение Cursor-like UX | Мягкий staging или явный UI copy; сохранить rollback | unit-тесты editReview |
| TD-010 | P1 | Доки backup/restore ≠ скрипты | Сбой ops при restore | Выровнять скрипты + доки; один поддерживаемый путь | Script dry-run в CI |
| TD-011 | P1 | Пробелы CI: нет extension/bot/chat E2E; большинство тестов SQLite | Ложная уверенность | Добавить job tsc; Postgres RLS; chat smoke | Расширить матрицу CI |
| TD-012 | P2 | `_monolith_snapshot.py` мёртв (~2046) | Шум, drift | Удалить после подтверждения неиспользования | Проверка графа импортов |
| TD-013 | P2 | Монолитный диспетчер `ssh_tool.py` | Связность | Разделить registries по семействам tools | Существующие policy tests + больше |
| TD-014 | P3 | ~~SkillManifest не enforced при load~~ | Сделано: loader валидирует + trust review | Держать evals зелёными при сменах каталога | `test_skills_platform.py` |
| TD-015 | P2 | Builtin agents `skills=[agent_id]` часто невалидны | Мёртвые skill binds | Маппить на реальные skill id или пусто | Тест согласованности каталога |
| TD-016 | P2 | Audit только write | Нет ops visibility | Read API + retention policy | Authz-тесты |
| TD-017 | P2 | Secrets «test» stub; vault WIP | Фальшивая валидация | Реальный probe или удалить | — |
| TD-018 | P2 | extract_memory / multitask echo | Вводящее в заблуждение durable work | Реализовать или скрыть из UI | Worker honesty уже есть |
| TD-019 | P2 | install.sh поднимает частичный stack | Сюрприз в prod | Документировать profiles; опциональный full install | — |
| TD-020 | P2 | EXT_VERSION 0.4.8 vs package 0.4.9 | Путаница в поддержке | Единый источник истины | Build-time inject |
| TD-021 | P3 | Architecture переклейка LiteLLM/pgvector | Эрозия доверия | Проход честности в доках | — |
| TD-022 | P3 | Большая web chat page; lint warnings hooks | Сопровождаемость | Разделить components | — |
| TD-023 | P3 | Открытая shared registration | Поверхность злоупотреблений | Флаг invite-only | Auth-тесты |
| TD-024 | P3 | Дефолтные JWT/seed secrets в compose | Dev leak → prod | Fail startup при defaults в production | env_safety tests |
| TD-025 | P2 | Ops workflow в основном in-memory; DB upsert опционален | Multi-process / restart теряет открытые инциденты | Подключить `store.upsert_incident` на каждом переходе; worker reclaim | Postgres incident lifecycle tests |
| TD-026 | P2 | Ops runbooks — simulated handlers | Реальный restart/deploy не выполняется | Привязать L1 к проверенным automation adapters с caps blast-radius | Contract tests на runbook + dry-run |

## Гипотезы (не измерено)

- H1: one-hub-per-DB часто в prod → серьёзность TD-001 операционно падает, но остаётся миной.
- H2: Жалобы на презентации — в основном renderer+gate, а не недостающий skill text.
- H3: Внедрение MCP SDK дешевле долгосрочно, чем закалка ручного JSON-RPC.