# One-command contributor lint/test path (Windows).
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

Write-Host "== version =="
uv run python scripts/check_version.py

Write-Host "== ruff =="
uv run ruff check .

Write-Host "== hub-ide contract =="
python scripts/check_hub_ide_contract.py

Write-Host "== pytest (default markers) =="
uv run pytest -q -m "not postgres and not libreoffice"

Write-Host "OK: dev_check finished"
