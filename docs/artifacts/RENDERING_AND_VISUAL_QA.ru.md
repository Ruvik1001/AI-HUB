# Рендеринг артефактов и visual QA

**Код:** `packages/artifact_factory/` — content models → design system → OOXML renderers → render pipeline → geometry/vision QA → bounded repair  
**Runbook:** [renderer-failure.md](../operations/runbooks/renderer-failure.md)

## Разделение ответственности

| Слой | Ответственность | Запрещено |
|-------|----------------|-------------|
| Content model (`content_models.py`) | Типизированные поля deck/doc, длины, layouts | OOXML / EMUs |
| Design system (`design_system.py`) | Theme, fonts, margins, входы contrast | LLM prose |
| Renderer (`renderers/*`) | Детерминированные python-pptx / python-docx | Вызов LLM |
| Render pipeline (`render/`) | Validate, workspace, LibreOffice PDF, raster, cleanup | Мутация content model |
| QA (`qa/`) | Structural + geometry + vision report | Silent pass |
| Repair (`qa/repair.py`) | Патч **typed model**, затем полный re-render | «Переписать только по скриншоту» |

## Pipeline

```
validate bytes/type/size
  → temp workspace
  → LibreOffice --headless → PDF (или явный CI stub PDF)
  → rasterize pages (pypdfium2 или FakeRaster)
  → geometry QA (model + OOXML fonts/overlap/density)
  → vision QA (images + safe brief + rubric; без секретов)
  → structured VisualQAReport
  → cleanup (если не AIHUB_ARTIFACT_RETAIN_RENDERS=1)
```

## Таксономия статусов (должна быть видна)

| Status | Значение |
|--------|---------|
| `structural_pass` / `structural_fail` | Model + OOXML checks |
| `visual_pass` / `visual_fail` | Geometry (+ vision) после **реального** LibreOffice PDF |
| `visual_check_not_performed` | LO недоступен или stub PDF — **не** тихий downgrade |
| `render_failed` | PDF/raster failed (timeout, corrupt, ошибка LO) |
| `qa_skipped` | Vision provider недоступен — advisory only |
| `repair_exhausted` | Достигнут cap итераций/времени/token/cost |

| Flag | Значение |
|------|---------|
| `qa.passed` | Structural OOXML OK |
| `qa.visual_qa_ready` | Только при реальном LO + visual_pass |
| `qa.visual_check_not_performed` | Обязателен, если visual_qa_ready=false из‑за отсутствия LO |

**Правило:** не заявляйте `visual_qa=ready` без LibreOffice/pinned artifact image.

## Бюджеты repair

По умолчанию: `max_iterations=2–3`, time 120s, caps token/cost. Каждая итерация: patch typed model → render → полный QA.

## Env

| Variable | Назначение |
|----------|---------|
| `AIHUB_ARTIFACT_LIBREOFFICE=1` | Запросить реальную конвертацию soffice |
| `AIHUB_ARTIFACT_ALLOW_STUB_PDF` | `0` в production; вне production по умолчанию allow |
| `AIHUB_ARTIFACT_FAKE_RASTER=1` | Принудительно FakeRasterBackend |
| `AIHUB_ARTIFACT_RETAIN_RENDERS=1` | Сохранять workspace before/after для eval |
| `AIHUB_ARTIFACT_LO_TIMEOUT` | Секунды LibreOffice (default 120) |

## Golden / regression

`evals/golden/{pptx,docx}/cases.yaml` — business report, technical design, executive/metrics/tutorial/proposal, смесь RU/EN.  
Runner: `ai_hub_artifact_factory.golden.run_all_golden()` → машиночитаемые scores `to_regression_dict()`.

## Форма примера отчёта

См. `VisualQAReport.to_dict()` — на issue: `page`, `severity`, `issue_type`, `evidence`, `suggested_fix`, `confidence`, плюс `statuses` и `sample_fixes`.