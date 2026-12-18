# Artifact Factory

Документы и презентации собирает отдельная фабрика — не удлинение prompt.

**Агенты ≠ артефакты.** Чат оркестрирует; `packages/artifact_factory` владеет brief → typed content → design system → render → QA → delivery.

## Пайплайн

1. Brief → 2. Fact bank → 3. Строгие content models → 4. Themes → 5. Renderers (`python-pptx` / `python-docx`) → 6. Структурный QA (+ опционально LibreOffice PDF) → 7. Delivery с `.qa.json`.

`doc_create` — tool entry. Office-логика не в `chat.py`. Счётчики вызовов — временный safety net, **не** proof качества.

Профиль `gost_oriented` — раскладка, **не** сертификат ГОСТ.

Golden evals: `packages/artifact_factory/evals/golden/`. ADR: [006](engineering/ADR/006-artifact-factory-renderers.md). EN: [artifacts.md](artifacts.md).
