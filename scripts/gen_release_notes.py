#!/usr/bin/env python3
"""Extract CHANGELOG section for VERSION into docs/releases/RELEASE_NOTES_GENERATED.md."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip().splitlines()[0].strip()
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    # Match ## [version] or ## version
    pat = re.compile(
        rf"^##\s+\[?{re.escape(version)}\]?[^\n]*\n(.*?)(?=^##\s+|\Z)",
        re.M | re.S,
    )
    m = pat.search(changelog)
    unreleased = re.search(r"^##\s+\[Unreleased\][^\n]*\n(.*?)(?=^##\s+|\Z)", changelog, re.M | re.S)
    body = ""
    if m:
        body = m.group(1).strip()
    elif unreleased:
        body = "_No dedicated section for this VERSION yet — Unreleased excerpt:_\n\n" + unreleased.group(1).strip()
    else:
        body = "_No CHANGELOG section found — fill manually before publish._"

    out = ROOT / "docs" / "releases" / "RELEASE_NOTES_GENERATED.md"
    out.write_text(
        f"# Release notes — {version}\n\n"
        f"Generated from `CHANGELOG.md`. Review before publishing.\n\n"
        f"Compatibility: `docs/releases/COMPATIBILITY_MATRIX.md`\n"
        f"Migrations: `docs/operations/MIGRATIONS.md`\n"
        f"Supply chain: `docs/releases/SUPPLY_CHAIN.md`\n\n"
        f"{body}\n",
        encoding="utf-8",
    )
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
