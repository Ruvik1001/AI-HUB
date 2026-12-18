#!/usr/bin/env python3
"""Fail CI when package import edges violate the architecture matrix."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "core" / "src"))

from ai_hub_core.architecture.deps import check_import_graph  # noqa: E402


def main() -> int:
    violations = check_import_graph(ROOT / "packages")
    if not violations:
        print("architecture OK: no dependency violations")
        return 0
    print(f"architecture FAIL: {len(violations)} violation(s)")
    for v in violations:
        print(f"  [{v.kind}] {v.package} -> {v.dependency} ({v.path})")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
