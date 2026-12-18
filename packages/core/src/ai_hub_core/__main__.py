"""CLI: python -m ai_hub_core migrate|current"""

from __future__ import annotations

import argparse
import os
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ai_hub_core", description="AI-HUB core ops CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_mig = sub.add_parser("migrate", help="Alembic upgrade to head (controlled release job)")
    p_mig.add_argument(
        "--database-url",
        default=os.getenv("DATABASE_URL"),
        help="SQLAlchemy URL (default: DATABASE_URL)",
    )
    p_mig.add_argument(
        "--revision",
        default="head",
        help="Target revision (default: head)",
    )

    p_cur = sub.add_parser("current", help="Print current Alembic revision")
    p_cur.add_argument("--database-url", default=os.getenv("DATABASE_URL"))

    args = parser.parse_args(argv)
    if args.cmd == "migrate":
        if not args.database_url:
            print("DATABASE_URL / --database-url required", file=sys.stderr)
            return 2
        from alembic import command

        from ai_hub_core.migrate import alembic_config

        command.upgrade(alembic_config(args.database_url), args.revision)
        print(f"migrate ok → {args.revision}")
        return 0
    if args.cmd == "current":
        if not args.database_url:
            print("DATABASE_URL / --database-url required", file=sys.stderr)
            return 2
        from alembic import command

        from ai_hub_core.migrate import alembic_config

        command.current(alembic_config(args.database_url))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
