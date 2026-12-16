#!/usr/bin/env python3
"""CLI Secrets onboarding wizard (mirrors Web API cards)."""

from __future__ import annotations

import argparse
from pathlib import Path

CARDS = [
    ("openrouter", "OPENROUTER_API_KEY", "https://openrouter.ai/keys"),
    ("openai", "OPENAI_API_KEY", "https://platform.openai.com/api-keys"),
    ("github", "GITHUB_TOKEN", "GitHub → Settings → Developer settings → Tokens"),
    ("telegram", "TELEGRAM_BOT_TOKEN", "@BotFather /newbot"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Hub secrets onboarding")
    parser.add_argument("--instance", required=True)
    parser.add_argument("--root", default=".", help="Repo root")
    args = parser.parse_args()
    inst = Path(args.root) / "instances" / args.instance
    example = inst / "secrets.env.example"
    target = inst / "secrets.env"
    if not example.exists():
        raise SystemExit(f"Missing {example} — copy instances/_template first")
    if not target.exists():
        target.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"Created {target}")
    print("Secrets cards:")
    for cid, env_key, how in CARDS:
        print(f"  [{cid}] set {env_key} — {how}")
    print(f"Edit {target}, then run install.sh --instance {args.instance}")
    print("Test via API POST /api/v1/secrets/test (owner/admin).")


if __name__ == "__main__":
    main()
