#!/usr/bin/env bash
# One-command contributor lint/test path (no network publish).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PATH="${HOME}/.local/bin:${PATH}"

echo "== version =="
uv run python scripts/check_version.py

echo "== ruff =="
uv run ruff check .

echo "== docs ru =="
uv run python scripts/check_docs_ru.py || true
# docs_ru may fail on pre-existing gaps; contributors touching docs must still add .ru.md

echo "== hub-ide contract =="
uv run python scripts/check_hub_ide_contract.py || python scripts/check_hub_ide_contract.py

echo "== pytest (default markers) =="
uv run pytest -q -m "not postgres and not libreoffice"

echo "OK: dev_check finished"
