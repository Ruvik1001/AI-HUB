#!/usr/bin/env bash
set -euo pipefail
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv sync
echo "Devcontainer ready. Run: ./scripts/dev_check.sh"
echo "Optional Compose stack: see docs/local-run.md (Postgres/Redis not auto-started)."
