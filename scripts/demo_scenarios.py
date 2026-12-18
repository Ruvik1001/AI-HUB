#!/usr/bin/env python3
"""Run reproducible public-proof demos via existing pytest modules.

No invented metrics. Exit non-zero on failure.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    pytest_args: tuple[str, ...]
    claim: str


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        id="mcp_chat",
        title="1. MCP grant → tool call from chat (beta)",
        pytest_args=("tests/test_mcp_chat_loop.py", "-q"),
        claim="MCP beta — not GA",
    ),
    Scenario(
        id="integrations_pr_path",
        title="2. Integrations / issue→task path (beta; sandbox experimental)",
        pytest_args=("tests/test_integrations_framework.py", "-q"),
        claim="Integrations beta; do not claim full coding E2E GA",
    ),
    Scenario(
        id="artifacts",
        title="3. Artifact Factory DOCX/PPTX structural QA (beta)",
        pytest_args=("tests/test_artifact_factory.py", "-q"),
        claim="Structural QA; LibreOffice visual QA optional",
    ),
    Scenario(
        id="meeting_tasks",
        title="4. Meeting consent / connector vertical (beta)",
        pytest_args=("tests/test_integrations_framework.py", "-q", "-k", "meeting_consent or catalog_includes"),
        claim="Meeting connector beta; transcript requires consent",
    ),
    Scenario(
        id="ops_5xx",
        title="5. Ops 5xx / incident allowlisted remediation (beta)",
        pytest_args=("tests/test_ops_incidents.py", "-q"),
        claim="Ops beta; L1 runbooks simulated — no free-form prod shell",
    ),
)


def _env() -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("LLM_MOCK", "1")
    env.setdefault("AIHUB_SKIP_ARQ", "1")
    env.setdefault("AIHUB_ALLOW_INLINE_TASKS", "1")
    env.setdefault("AIHUB_APPROVALS_MEMORY", "1")
    env.setdefault("AIHUB_INTEGRATIONS_MOCK", "1")
    env.setdefault("INTEGRATION_SECRET_KEY", "demo-integration-secret-key-please-change")
    return env


def run_one(scenario: Scenario) -> int:
    print(f"\n=== {scenario.title} ===")
    print(f"claim: {scenario.claim}")
    cmd = [sys.executable, "-m", "pytest", *scenario.pytest_args]
    print("exec:", " ".join(cmd))
    proc = subprocess.run(cmd, env=_env(), check=False)
    status = "PASS" if proc.returncode == 0 else "FAIL"
    print(f"result: {status} (exit {proc.returncode})")
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--scenario", action="append", default=[])
    args = parser.parse_args()

    if args.list:
        for s in SCENARIOS:
            print(f"{s.id}\t{s.title}")
        return 0

    selected: list[Scenario]
    if args.all or not args.scenario:
        selected = list(SCENARIOS)
    else:
        by_id = {s.id: s for s in SCENARIOS}
        missing = [i for i in args.scenario if i not in by_id]
        if missing:
            print("unknown scenarios:", ", ".join(missing), file=sys.stderr)
            return 2
        selected = [by_id[i] for i in args.scenario]

    codes = [run_one(s) for s in selected]
    failed = sum(1 for c in codes if c != 0)
    print(f"\nsummary: {len(codes) - failed}/{len(codes)} passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
