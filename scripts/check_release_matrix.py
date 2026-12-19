#!/usr/bin/env python3
"""Fail if independent component versions disagree with the Hub/IDE contract."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "docs" / "contracts" / "HUB_IDE_CONTRACT.json"
ALEMBIC_DIR = ROOT / "packages" / "core" / "alembic" / "versions"
RUNTIME_VERSION = ROOT / "apps" / "local-runtime" / "src" / "ai_hub_local_runtime" / "version.py"
BUNDLE = ROOT / "deploy" / "BUNDLE_SCHEMA"
SIBLING_IDE_VERSION = ROOT.parent / "AI-HUB-IDE" / "IDE_VERSION"


def _alembic_head() -> str:
    revisions: dict[str, str | None] = {}
    for path in ALEMBIC_DIR.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        rev = re.search(r'^revision\s*=\s*"([^"]+)"', text, re.M)
        down = re.search(r'^down_revision\s*=\s*(None|"([^"]+)")', text, re.M)
        if not rev:
            continue
        down_val = None if down and down.group(1) == "None" else (down.group(2) if down else None)
        revisions[rev.group(1)] = down_val
    parents = {v for v in revisions.values() if v}
    heads = [r for r in revisions if r not in parents]
    if len(heads) != 1:
        raise SystemExit(f"FAIL: expected one alembic head, got {heads}")
    return heads[0]


def main() -> int:
    data = json.loads(CONTRACT.read_text(encoding="utf-8"))
    versions = data["versions"]
    product = (ROOT / "VERSION").read_text(encoding="utf-8").strip().splitlines()[0].strip()
    bundle = BUNDLE.read_text(encoding="utf-8").strip().splitlines()[0].strip()
    runtime_src = RUNTIME_VERSION.read_text(encoding="utf-8")
    runtime = re.search(r'^RUNTIME_VERSION\s*=\s*"([^"]+)"', runtime_src, re.M)
    if not runtime:
        print("FAIL: RUNTIME_VERSION missing")
        return 1
    head = _alembic_head()

    checks = {
        "backend": (product, versions["backend"], data["hub"]["currentProductVersion"]),
        "extension": (versions["extension"], data["ide"]["extensionVersion"]),
        "localRuntime": (runtime.group(1), versions["localRuntime"], data["localRuntime"]["currentProductVersion"]),
        "deploymentBundleSchema": (bundle, versions["deploymentBundleSchema"], data["deployment"]["bundleSchema"]),
        "codeOssPin": (versions["codeOssPin"], data["ide"]["recommendedHost"]["upstreamTag"]),
        "alembicHead": (head, versions["alembicHead"], data["deployment"]["alembicHead"]),
        "ide": (versions["ide"], data["ide"]["productVersion"]),
    }
    failed = False
    for name, values in checks.items():
        if len(set(values)) != 1:
            print(f"FAIL: {name} mismatch {values}")
            failed = True
    if versions["codeOssPin"] == versions["ide"]:
        print("FAIL: Code-OSS pin must not be used as the IDE product version")
        failed = True
    if SIBLING_IDE_VERSION.is_file():
        ide = SIBLING_IDE_VERSION.read_text(encoding="utf-8").strip().splitlines()[0].strip()
        if ide != versions["ide"]:
            print(f"FAIL: sibling IDE_VERSION={ide!r} != contract {versions['ide']!r}")
            failed = True
        else:
            print(f"OK: sibling IDE_VERSION={ide}")
    if failed:
        return 1
    print(
        "OK: matrix "
        f"backend={product} ide={versions['ide']} extension={versions['extension']} "
        f"runtime={runtime.group(1)} bundle={bundle} alembic={head} oss={versions['codeOssPin']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
