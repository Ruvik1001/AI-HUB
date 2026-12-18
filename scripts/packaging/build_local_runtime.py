#!/usr/bin/env python3
"""Build Local Inference Runtime wheel/sdist — no model weights in the package."""

from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "apps" / "local-runtime"
OUT = ROOT / "dist" / "local-runtime"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    meta = {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "package": "ai-hub-local-runtime",
        "includes_model_weights": False,
    }
    (args.out / "build-meta.txt").write_text(
        "\n".join(f"{k}={v}" for k, v in meta.items()) + "\n", encoding="utf-8"
    )

    # Prefer `uv build` (workspace); fall back to python -m build if available
    uv = shutil.which("uv")
    if uv:
        subprocess.check_call(
            [uv, "build", "--package", "ai-hub-local-runtime", "--out-dir", str(args.out)],
            cwd=ROOT,
        )
    else:
        cmd = [sys.executable, "-m", "build", "--outdir", str(args.out), str(PKG)]
        try:
            subprocess.check_call(cmd, cwd=ROOT)
        except (subprocess.CalledProcessError, FileNotFoundError) as exc:
            print(
                "build_tool_missing: install uv or `python -m pip install build`",
                file=sys.stderr,
            )
            raise SystemExit(1) from exc

    # Guard: refuse if any large weight leaked into dist
    for p in args.out.rglob("*"):
        if p.suffix.lower() in {".gguf", ".safetensors", ".bin"} and p.stat().st_size > 1_000_000:
            print(f"REFUSE: model weight in package: {p}", file=sys.stderr)
            return 2

    wheels = list(args.out.glob("*.whl"))
    print(f"built_wheels={len(wheels)} out={args.out}")
    for w in wheels:
        print(f"  {w.name}")
    return 0 if wheels else 1


if __name__ == "__main__":
    raise SystemExit(main())
