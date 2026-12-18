#!/usr/bin/env python3
"""Generate THIRD_PARTY_NOTICES.md from uv export or installed distributions.

Never invents license text; records names/versions/declared licenses only.
"""

from __future__ import annotations

import importlib.metadata as md
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "THIRD_PARTY_NOTICES.md"


def _uv_export() -> str | None:
    try:
        return subprocess.check_output(
            ["uv", "export", "--no-dev", "--no-emit-workspace", "-o", "-"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.STDOUT,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"WARN: uv export failed ({exc}); falling back to installed metadata", file=sys.stderr)
        return None


def _installed_rows() -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for dist in sorted(md.distributions(), key=lambda d: (d.metadata["Name"] or "").lower()):
        name = dist.metadata["Name"] or "?"
        if name.lower().startswith("ai-hub"):
            continue
        ver = dist.version or "?"
        license_ = (dist.metadata.get("License") or "").strip()
        if not license_:
            classifiers = dist.metadata.get_all("Classifier") or []
            lic_cls = [c for c in classifiers if c.startswith("License ::")]
            license_ = "; ".join(lic_cls) if lic_cls else "UNKNOWN"
        rows.append((name, ver, license_[:200]))
    return rows


def main() -> int:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    lines = [
        "# Third-party notices",
        "",
        f"Generated: {now} (UTC).",
        "Hub product license: MIT (`LICENSE`).",
        "This list is derived from locked / installed workspace dependencies.",
        "It is **not** a legal opinion. Review before redistribution.",
        "",
    ]

    export = _uv_export()
    if export:
        lines.extend(["## Dependency pins (uv export excerpt)", "", "```"])
        n = 0
        for raw in export.splitlines():
            if raw.startswith("#") or raw.startswith("-e ") or not raw.strip():
                continue
            lines.append(raw[:200])
            n += 1
            if n >= 350:
                lines.append("… truncated …")
                break
        lines.append("```")
        lines.append("")
    else:
        lines.append("_uv export unavailable — listing installed non-workspace distributions._")
        lines.append("")

    lines.extend(["## Installed distributions (name / version / declared license)", "", "| Package | Version | License |", "|---------|---------|---------|"])
    for name, ver, lic in _installed_rows():
        safe_lic = lic.replace("|", "/").replace("\n", " ")
        lines.append(f"| {name} | {ver} | {safe_lic} |")

    lines.extend(
        [
            "",
            "## License scan",
            "",
            "CI runs `scripts/check_license_policy.py` (deny-list).",
            "Disallowed copyleft in distributed runtime images must fail the release gate.",
            "",
            "## Proprietary / marketplace content",
            "",
            "Release artifacts must **not** include proprietary VS Marketplace assets or closed model weights.",
            "IDE overlay uses Open VSX / bundled allowlist only.",
            "",
        ]
    )
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
