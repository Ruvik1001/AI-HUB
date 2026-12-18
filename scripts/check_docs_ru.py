#!/usr/bin/env python3
"""Fail if project markdown under docs/ (and root SECURITY.md) lacks a sibling .ru.md."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {".cache", "node_modules", "tmp", ".pytest_cache", "vendor"}


def should_skip(path: Path) -> bool:
    return any(p in SKIP_PARTS for p in path.parts)


def main() -> int:
    missing: list[str] = []
    roots = [ROOT / "docs"]
    for name in ("SECURITY.md", "CONTRIBUTING.md", "README.md"):
        p = ROOT / name
        if p.is_file():
            roots.append(p)

    files: list[Path] = []
    for root in roots:
        if root.is_file():
            files.append(root)
        else:
            files.extend(root.rglob("*.md"))

    for path in sorted(files):
        if should_skip(path.relative_to(ROOT)):
            continue
        if path.name.endswith(".ru.md"):
            continue
        if path.name == "CHANGELOG.md":
            continue
        ru = path.with_name(path.stem + ".ru.md")
        if not ru.is_file():
            missing.append(str(path.relative_to(ROOT)).replace("\\", "/"))

    if missing:
        print("Missing Russian translations (.ru.md):")
        for m in missing:
            print(f"  - {m}")
        print(f"Total: {len(missing)}")
        return 1
    print("docs_ru_ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
