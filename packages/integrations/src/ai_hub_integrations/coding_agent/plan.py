"""Durable coding plan — expected files, tests, risk, permissions."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class CodingPlan:
    summary: str
    expected_files: list[str] = field(default_factory=list)
    expected_tests: list[str] = field(default_factory=list)
    risk: str = "write_reversible"
    permissions: list[str] = field(default_factory=lambda: ["repo:contents:write", "repo:pull_requests:write"])
    auto_merge: bool = False
    auto_deploy: bool = False
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_plan(
    *,
    owner: str,
    repo: str,
    issue_number: int,
    title: str,
    fixture_mode: bool = False,
) -> CodingPlan:
    if fixture_mode:
        return CodingPlan(
            summary=f"Fixture coding agent for {owner}/{repo}#{issue_number}: {title}",
            expected_files=["src/app.py", ".aihub/CHANGE_LOG.md"],
            expected_tests=["tests/test_app.py"],
            risk="write_reversible",
            permissions=["sandbox:write", "tests:run", "pr:draft"],
        )
    return CodingPlan(
        summary=f"Coding agent plan for {owner}/{repo}#{issue_number}: {title}",
        expected_files=[".aihub/CHANGE_LOG.md"],
        expected_tests=[],  # discovered from repo after checkout
        risk="write_reversible",
        permissions=["sandbox:write", "tests:run", "pr:draft"],
    )
