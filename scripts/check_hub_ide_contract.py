#!/usr/bin/env python3
"""Validate HUB_IDE_CONTRACT.json against VERSION and optional sibling IDE copy."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "docs" / "contracts" / "HUB_IDE_CONTRACT.json"
VERSION = ROOT / "VERSION"
SIBLING = ROOT.parent / "AI-HUB-IDE" / "docs" / "contracts" / "HUB_IDE_CONTRACT.json"
SIBLING_EXT = ROOT.parent / "AI-HUB-IDE" / "extensions" / "ai-hub" / "package.json"
SIBLING_UPSTREAM = ROOT.parent / "AI-HUB-IDE" / "UPSTREAM"


def main() -> int:
    if not CONTRACT.is_file():
        print("FAIL: missing docs/contracts/HUB_IDE_CONTRACT.json", file=sys.stderr)
        return 1
    data = json.loads(CONTRACT.read_text(encoding="utf-8"))
    product = VERSION.read_text(encoding="utf-8").strip().splitlines()[0].strip()
    declared = data["hub"]["currentProductVersion"]
    if product != declared:
        print(f"FAIL: VERSION={product!r} != contract hub.currentProductVersion={declared!r}")
        return 1

    if SIBLING.is_file():
        other = json.loads(SIBLING.read_text(encoding="utf-8"))
        a = {k: v for k, v in data.items() if k != "$schema_comment"}
        b = {k: v for k, v in other.items() if k != "$schema_comment"}
        if a != b:
            print("FAIL: AI-HUB and AI-HUB-IDE HUB_IDE_CONTRACT.json diverge")
            return 1
        print("OK: sibling IDE contract matches")

    if SIBLING_EXT.is_file():
        pkg = json.loads(SIBLING_EXT.read_text(encoding="utf-8"))
        if pkg.get("version") != data["ide"]["extensionVersion"]:
            print(
                f"FAIL: extension package.json version={pkg.get('version')!r} "
                f"!= contract {data['ide']['extensionVersion']!r}"
            )
            return 1
        engines = (pkg.get("engines") or {}).get("vscode", "")
        if data["ide"]["minHostVscode"] not in engines and not engines.startswith("^1.90"):
            print(f"WARN: engines.vscode={engines!r} vs minHost={data['ide']['minHostVscode']}")

    if SIBLING_UPSTREAM.is_file():
        text = SIBLING_UPSTREAM.read_text(encoding="utf-8")
        tag = data["ide"]["recommendedHost"]["upstreamTag"]
        if f"UPSTREAM_TAG={tag}" not in text:
            print(f"FAIL: UPSTREAM tag missing {tag}")
            return 1

    versions = data.get("versions") or {}
    if versions.get("backend") != product:
        print(f"FAIL: versions.backend={versions.get('backend')!r} != VERSION={product!r}")
        return 1
    if versions.get("extension") != data["ide"]["extensionVersion"]:
        print("FAIL: versions.extension diverges from ide.extensionVersion")
        return 1
    if versions.get("ide") != data["ide"].get("productVersion"):
        print("FAIL: versions.ide diverges from ide.productVersion")
        return 1
    if versions.get("codeOssPin") == versions.get("ide"):
        print("FAIL: Code-OSS pin must not be the IDE product version")
        return 1

    print(f"OK: contract product={product} extension={data['ide']['extensionVersion']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
