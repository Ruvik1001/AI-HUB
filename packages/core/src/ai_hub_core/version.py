"""Authoritative product version — single source: repo-root ``VERSION`` file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path


def _candidates() -> list[Path]:
    here = Path(__file__).resolve()
    out: list[Path] = []
    # packages/core/src/ai_hub_core/version.py → repo root = parents[4]
    for parent in here.parents:
        out.append(parent / "VERSION")
    out.append(Path.cwd() / "VERSION")
    return out


@lru_cache(maxsize=1)
def product_version() -> str:
    for path in _candidates():
        if path.is_file():
            text = path.read_text(encoding="utf-8").strip().splitlines()
            if text and text[0].strip() and not text[0].strip().startswith("#"):
                return text[0].strip()
    return "0.0.0-dev"


def is_prerelease(version: str | None = None) -> bool:
    v = (version or product_version()).lower()
    return any(x in v for x in ("-pilot", "-rc", "-alpha", "-beta", "-dev", ".dev"))
