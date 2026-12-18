# Local Inference Runtime — установка / обновление / удаление

Веса моделей **не** входят в пакет. Модели ставятся через Local AI Manager или API реестра после установки.

См. английскую версию: [INSTALL.md](INSTALL.md).

## Кратко

```bash
uv sync --all-packages
python scripts/packaging/build_local_runtime.py
aihub-local-runtime serve --adapter fixture
aihub-local-runtime diagnose --json
```

Привязка по умолчанию: `127.0.0.1:8741`. Данные: `~/.aihub/local-runtime/`.

Платформы без зелёного CI (ARM64 / macOS) помечены как **NOT VERIFIED** — не объявляйте их поддерживаемыми.
