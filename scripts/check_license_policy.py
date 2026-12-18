#!/usr/bin/env python3
"""Fail if runtime dependency licenses hit a deny list (best-effort via METADATA)."""

from __future__ import annotations

import importlib.metadata as md
import sys

# Conservative deny for distributed self-hosted runtime (MIT product).
DENY_SUBSTRINGS = (
    "GPL-3",
    "GPLv3",
    "AGPL",
    "SSPL",
    "Commons Clause",
)

# Packages we ship that are known OK even if classifiers are messy
ALLOW_PACKAGES = frozenset({"ai-hub-factory", "ai-hub-core", "pip", "setuptools", "wheel"})


def main() -> int:
    bad: list[str] = []
    for dist in md.distributions():
        name = dist.metadata["Name"] if dist.metadata.get("Name") else dist.name
        if not name or name.lower().replace("_", "-") in {a.lower() for a in ALLOW_PACKAGES}:
            continue
        if name.startswith("ai-hub-"):
            continue
        license_str = " ".join(
            filter(
                None,
                [
                    dist.metadata.get("License"),
                    dist.metadata.get("License-Expression"),
                    " ".join(dist.metadata.get_all("Classifier") or []),
                ],
            )
        )
        for deny in DENY_SUBSTRINGS:
            if deny.lower() in license_str.lower():
                # Classifier "License :: OSI Approved :: GNU …" hits AGPL/GPL — check carefully
                if deny.startswith("GPL") and "LGPL" in license_str.upper():
                    continue
                bad.append(f"{name}: matched {deny!r} in {license_str[:120]!r}")
                break
    if bad:
        print("license policy FAIL:")
        for b in bad[:50]:
            print(f"  {b}")
        return 1
    print("license policy OK (no deny-list hits in installed distributions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
