#!/usr/bin/env python3
"""Generate instance secrets into secrets.env without printing values."""

from __future__ import annotations

import argparse
import os
import secrets
from pathlib import Path

KEYS = (
    "POSTGRES_PASSWORD",
    "JWT_SECRET",
    "AIHUB_MCP_GATEWAY_TOKEN",
    "INTERNAL_BOT_SECRET",
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Hub instance secrets")
    parser.add_argument("--instance", required=True)
    parser.add_argument("--root", default=".")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    root = Path(args.root)
    inst = root / "instances" / args.instance
    example = inst / "secrets.env.example"
    if not example.is_file():
        example = root / "instances" / "_template" / "secrets.env.example"
    target = inst / "secrets.env"
    if args.dry_run:
        print(f"DRY-RUN would write generated secrets to {target} (values not printed)")
        return 0
    inst.mkdir(parents=True, exist_ok=True)
    text = example.read_text(encoding="utf-8") if example.is_file() else ""
    generated = {key: secrets.token_urlsafe(32) for key in KEYS}
    generated["SEED_OWNER_PASSWORD"] = secrets.token_urlsafe(18)
    generated["SEED_MEMBER_PASSWORD"] = secrets.token_urlsafe(18)
    lines: list[str] = []
    seen: set[str] = set()
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key = line.split("=", 1)[0]
            if key in generated:
                lines.append(f"{key}={generated[key]}")
                seen.add(key)
                continue
        lines.append(line)
    for key, value in generated.items():
        if key not in seen:
            lines.append(f"{key}={value}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    print(f"wrote {target} (values not printed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
