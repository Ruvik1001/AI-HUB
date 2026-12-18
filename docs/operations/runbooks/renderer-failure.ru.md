# Runbook — сбой artifact renderer

**Симптомы:** в `qa.statuses` есть `render_failed` или `qa_skipped`; в notes `libreoffice_*`; gate чата блокирует при QA fail; нет `pdf_bytes`.

## Триаж

1. Прочитать `qa.notes` + `qa.statuses` + первый issue `render_*` / `libreoffice_*`.
2. Проверить бинарник: `which soffice` / `libreoffice` в образе **worker** (не только на ноутбуке).
3. Различить:
   - `libreoffice_not_installed` → установить или принять stub только вне prod
   - `libreoffice_timeout` → поднять `AIHUB_ARTIFACT_LO_TIMEOUT`, упростить deck
   - `libreoffice_failed` / `libreoffice_invalid_pdf` → битый OOXML или версия LO; перерендер из typed model
   - `rasterize_failed` → установить `pypdfium2` или `AIHUB_ARTIFACT_FAKE_RASTER=1` для превью
   - `file_too_large` / `corrupt_or_malicious_header` → отклонить вход; не открывать

## Mitigate

| Действие | Как |
|--------|-----|
| Снять visual path | `AIHUB_ARTIFACT_LIBREOFFICE=0` (только structural; статусы должны показывать `qa_skipped`) |
| Истина на staging | LibreOffice в образе worker; `ALLOW_STUB_PDF=0` |
| Сохранить доказательства | `AIHUB_ARTIFACT_RETAIN_RENDERS=1` один раз; собрать workspace; выключить |
| Шторм repair | Лимиты итераций уже ограничены — проверить `repair_stop` |

## Verify

1. `pytest tests/test_artifact_visual_qa.py -q`
2. Вручную: создать pptx с `attempt_libreoffice=True`, ожидать `pdf_bytes` и явный `visual_pass` true/false.
3. Golden: `run_all_golden().failed == 0`