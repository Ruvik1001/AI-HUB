"""Map product SemVer channel labels ↔ PEP 440 packaging versions.

Product ``VERSION`` may use SemVer pre-release labels (``-pilot``, ``-rc.N``).
Python packaging / ``uv`` require PEP 440; these helpers keep both honest.
"""

from __future__ import annotations

import re


def product_to_pep440(product: str) -> str:
    v = product.strip()
    if re.fullmatch(r"\d+\.\d+\.\d+", v):
        return v
    m = re.fullmatch(r"(\d+\.\d+\.\d+)-pilot(?:\.\d+)?", v, re.I)
    if m:
        return f"{m.group(1)}a0"
    m = re.fullmatch(r"(\d+\.\d+\.\d+)-rc\.(\d+)", v, re.I)
    if m:
        return f"{m.group(1)}rc{m.group(2)}"
    m = re.fullmatch(r"(\d+\.\d+\.\d+)-(?:alpha|a)(\d*)", v, re.I)
    if m:
        n = m.group(2) or "0"
        return f"{m.group(1)}a{n}"
    m = re.fullmatch(r"(\d+\.\d+\.\d+)-(?:beta|b)(\d*)", v, re.I)
    if m:
        n = m.group(2) or "0"
        return f"{m.group(1)}b{n}"
    m = re.fullmatch(r"(\d+\.\d+\.\d+)-dev(?:\.(\d+))?", v, re.I)
    if m:
        n = m.group(2) or "0"
        return f"{m.group(1)}.dev{n}"
    if v.endswith("-dev") or v == "0.0.0-dev":
        base = v[: -len("-dev")] if v.endswith("-dev") else "0.0.0"
        if not re.fullmatch(r"\d+\.\d+\.\d+", base):
            base = "0.0.0"
        return f"{base}.dev0"
    raise ValueError(f"unsupported product version for PEP 440 map: {product!r}")
