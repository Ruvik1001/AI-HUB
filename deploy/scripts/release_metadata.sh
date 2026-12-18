#!/usr/bin/env bash
# Emit release metadata JSON + checksums for promoted digests.
set -euo pipefail
OUT="${1:-release-metadata.json}"
VERSION="${DEPLOYMENT_VERSION:-unknown}"
GIT_SHA="$(git rev-parse HEAD 2>/dev/null || echo unknown)"
STAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

python3 - <<PY
import json, os
meta = {
  "deployment_version": os.environ.get("DEPLOYMENT_VERSION", "unknown"),
  "git_sha": "${GIT_SHA}",
  "created_at": "${STAMP}",
  "images": {
    "api": os.environ.get("AIHUB_IMAGE_API", ""),
    "worker": os.environ.get("AIHUB_IMAGE_WORKER", ""),
    "migrate": os.environ.get("AIHUB_IMAGE_MIGRATE", ""),
    "artifact": os.environ.get("AIHUB_IMAGE_ARTIFACT", ""),
    "web": os.environ.get("AIHUB_IMAGE_WEB", ""),
  },
  "compat": "docs/operations/COMPATIBILITY_MATRIX.md",
  "changelog": "CHANGELOG.md",
}
open("${OUT}", "w", encoding="utf-8").write(json.dumps(meta, indent=2) + "\n")
print("wrote ${OUT}")
PY
sha256sum "$OUT" | tee "${OUT}.sha256"
