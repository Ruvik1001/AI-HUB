# PROGRESS — Prompt 08 (Artifact Factory / visual QA)

| Поле | Значение |
|------|----------|
| Дата (UTC) | 2026-12-18 |
| Статус | **DONE_WITH_LIMITATIONS** |
| Live LibreOffice CI | **NOT RUN** |
| Push | не выполнялся |
| HEAD | `e2229db` (dirty 00–08) |

## Сделано

Честные флаги `visual_qa_ready` / `visual_check_not_performed`; package+provenance; required golden archetypes; capability reporting; Dockerfile.artifact (pin digest при сборке).

## Тесты

`test_artifact_factory`: **17 passed, 1 skipped**. Live LO: **NOT RUN**.

## Ограничения

Без LibreOffice нельзя заявлять `visual_qa=ready`. Pixel golden snapshots — нет без LO job.

## Далее

Prompt **09**.
