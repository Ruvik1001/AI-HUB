# Runbook — Artifact renderer failure

**Symptoms:** `qa.statuses` contains `render_failed` or `qa_skipped`; notes `libreoffice_*`; chat gate blocks on QA fail; no `pdf_bytes`.

## Triage

1. Read `qa.notes` + `qa.statuses` + first `render_*` / `libreoffice_*` issue.
2. Confirm binary: `which soffice` / `libreoffice` on the **worker** image (not only laptop).
3. Distinguish:
   - `libreoffice_not_installed` → install or accept stub only in non-prod
   - `libreoffice_timeout` → raise `AIHUB_ARTIFACT_LO_TIMEOUT`, simplify deck
   - `libreoffice_failed` / `libreoffice_invalid_pdf` → corrupt OOXML or LO version; re-render from typed model
   - `rasterize_failed` → install `pypdfium2` or set `AIHUB_ARTIFACT_FAKE_RASTER=1` for previews
   - `file_too_large` / `corrupt_or_malicious_header` → reject input; do not open

## Mitigate

| Action | How |
|--------|-----|
| Drain visual path | Set `AIHUB_ARTIFACT_LIBREOFFICE=0` (structural-only; statuses must show `qa_skipped`) |
| Staging truth | Install LibreOffice in worker image; `ALLOW_STUB_PDF=0` |
| Retain evidence | `AIHUB_ARTIFACT_RETAIN_RENDERS=1` once; collect workspace; turn off |
| Repair storm | Caps already bound iterations — check `repair_stop` |

## Verify

1. `pytest tests/test_artifact_visual_qa.py -q`
2. Manual: create pptx with `attempt_libreoffice=True`, expect `pdf_bytes` and `visual_pass` true/false explicitly.
3. Golden: `run_all_golden().failed == 0`
