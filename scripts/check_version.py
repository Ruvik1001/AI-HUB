#!/usr/bin/env python3
"""Fail if VERSION disagrees with packaging PEP 440 map / product API wiring."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from pep440_map import product_to_pep440  # noqa: E402


def main() -> int:
    ver_path = ROOT / "VERSION"
    if not ver_path.is_file():
        print("FAIL: VERSION file missing")
        return 1
    version = ver_path.read_text(encoding="utf-8").strip().splitlines()[0].strip()
    if not version:
        print("FAIL: VERSION empty")
        return 1

    try:
        expected_pep = product_to_pep440(version)
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 1

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.M)
    if not m:
        print("FAIL: root pyproject.toml version not found")
        return 1
    if m.group(1) != expected_pep:
        print(
            f"FAIL: pyproject version {m.group(1)!r} != PEP 440 map of VERSION "
            f"{version!r} → {expected_pep!r}"
        )
        return 1

    product = (ROOT / "apps/api/src/ai_hub_api/routers/product.py").read_text(encoding="utf-8")
    if "product_version" not in product and f'"{version}"' not in product:
        print("FAIL: product.py does not reference product_version() or VERSION string")
        return 1

    print(f"version OK: product={version} pep440={expected_pep}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
