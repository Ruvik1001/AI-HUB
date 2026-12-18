#!/usr/bin/env python3
"""Soft complexity report (not a hard CI gate).

Usage:
  uv run python scripts/complexity_soft_check.py

Soft guidelines (ADR-005):
  - warn when a function exceeds ~40 McCabe complexity OR ~250 lines
  - extract by change-reason / SoC, not by line count alone
  - known orchestration gods may stay large until characterization + split lands
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = [
    ROOT / "apps/api/src/ai_hub_api/services",
    ROOT / "packages/agents/src/ai_hub_agents",
]
SOFT_COMPLEXITY = 40
SOFT_LINES = 250
WATCH = {
    "chat.py",
    "doc_tool.py",
    "doc_ooxml_legacy.py",
    "chat_tool_matrix.py",
    "chat_session_mode.py",
}


def complexity(node: ast.AST) -> int:
    """Rough McCabe: branches + 1."""
    score = 1
    for child in ast.walk(node):
        if isinstance(
            child,
            (
                ast.If,
                ast.For,
                ast.AsyncFor,
                ast.While,
                ast.ExceptHandler,
                ast.With,
                ast.AsyncWith,
                ast.Assert,
            ),
        ):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(0, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            score += 1
    return score


def main() -> int:
    rows: list[tuple[int, int, str, str]] = []
    for base in TARGETS:
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.py")):
            if path.name.startswith("_"):
                continue
            src = path.read_text(encoding="utf-8")
            try:
                tree = ast.parse(src)
            except SyntaxError as exc:
                print(f"SKIP {path}: {exc}", file=sys.stderr)
                continue
            for node in tree.body:
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                lines = (node.end_lineno or node.lineno) - node.lineno + 1
                cx = complexity(node)
                if lines >= SOFT_LINES or cx >= SOFT_COMPLEXITY or path.name in WATCH:
                    rel = path.relative_to(ROOT).as_posix()
                    rows.append((cx, lines, rel, node.name))
    rows.sort(reverse=True)
    print(f"soft limits: complexity>={SOFT_COMPLEXITY} or lines>={SOFT_LINES}")
    print(f"{'cx':>4} {'lines':>5}  symbol")
    for cx, lines, rel, name in rows[:40]:
        flag = " *" if cx >= SOFT_COMPLEXITY or lines >= SOFT_LINES else ""
        print(f"{cx:4d} {lines:5d}  {rel}:{name}{flag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
