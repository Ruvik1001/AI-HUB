"""Full Issue → sandbox → tests → Draft PR orchestration."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from ai_hub_integrations.coding_agent.clarify import assess_acceptance
from ai_hub_integrations.coding_agent.plan import CodingPlan, build_plan
from ai_hub_integrations.coding_agent.policy import evaluate_issue_policy, redact_mapping
from ai_hub_integrations.coding_agent.publisher import publish_draft_pr
from ai_hub_integrations.coding_agent.sandbox import (
    apply_fixture_fix,
    cleanup_workspace,
    collect_diff_files,
    create_workspace_from_fixture,
    run_tests_isolated,
)
from ai_hub_integrations.coding_agent.scans import redact_report, secret_scan_files


@dataclass
class CodingAgentResult:
    ok: bool
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    mock: bool = False


def _use_fixture(*, mock: bool | None, access_token: str | None) -> bool:
    if os.getenv("AIHUB_CODING_USE_FIXTURE", "").lower() in {"1", "true", "yes"}:
        return True
    if os.getenv("AIHUB_CODING_LIVE_CLONE", "").lower() in {"1", "true", "yes"}:
        # Explicit live path — do not fall back to fixture
        return False
    env_mock = (os.getenv("AIHUB_INTEGRATIONS_MOCK") or "").lower() in {"1", "true", "yes"}
    token = (access_token or "").strip()
    if mock is True:
        return True
    return env_mock or token.startswith("gho_mock") or not token


async def run_coding_agent_workflow(
    *,
    owner: str,
    repo: str,
    issue_number: int,
    issue_title: str,
    issue_body: str = "",
    base_branch: str = "main",
    access_token: str | None = None,
    mock: bool | None = None,
    task_id: str | None = None,
    acceptance: list[str] | None = None,
    skip_tests: bool = False,
    apply_fix: bool = True,
) -> CodingAgentResult:
    """Run coding agent with mandatory test gate before Draft PR.

    ``skip_tests`` is rejected (always False in production path).
    Token is never passed into the sandbox/test subprocess.
    """
    owner = (owner or "").strip()
    repo = (repo or "").strip()
    if not owner or not repo or not issue_number:
        return CodingAgentResult(ok=False, error="owner_repo_issue_required")

    if skip_tests:
        return CodingAgentResult(ok=False, error="skip_tests_forbidden")

    fixture_mode = _use_fixture(mock=mock, access_token=access_token)
    policy = evaluate_issue_policy(
        owner=owner,
        repo=repo,
        title=issue_title,
        body=issue_body,
        fixture_mode=fixture_mode,
    )
    if not policy.allowed:
        return CodingAgentResult(ok=False, error=policy.reason or "policy_denied")

    clarify = assess_acceptance(
        title=policy.scrubbed_title,
        body=policy.scrubbed_body,
        acceptance=acceptance,
    )
    if clarify.needs_clarification:
        return CodingAgentResult(
            ok=False,
            error=clarify.reason or "clarification_required",
            data={
                "needs_clarification": True,
                "unsafe": clarify.unsafe,
                "injection_detected": policy.injection_detected,
            },
        )

    plan: CodingPlan = build_plan(
        owner=owner,
        repo=repo,
        issue_number=issue_number,
        title=policy.scrubbed_title,
        fixture_mode=fixture_mode,
    )

    workspace = None
    base_sha = ""
    tool_calls: list[dict[str, Any]] = []
    try:
        if fixture_mode:
            workspace, base_sha = create_workspace_from_fixture()
        else:
            return CodingAgentResult(
                ok=False,
                error="live_clone_not_configured",
                data={
                    "hint": "Set AIHUB_CODING_USE_FIXTURE=1 for sandbox fixture, "
                    "or AIHUB_CODING_LIVE_CLONE=1 with clone wiring (future)",
                },
            )

        # Prove tests fail before fix when apply_fix will run (optional diagnostic)
        changed: list[str] = []
        if apply_fix:
            if fixture_mode:
                changed = apply_fixture_fix(workspace, tool_calls)
            else:
                return CodingAgentResult(ok=False, error="agent_implement_unavailable")
        plan.tool_calls = list(tool_calls)
        plan.expected_files = changed or plan.expected_files

        # High-risk path gate
        from ai_hub_integrations.coding_agent.policy import classify_paths

        risky = classify_paths(changed)
        if risky and not (os.getenv("AIHUB_CODING_ALLOW_HIGH_RISK") or "").lower() in {
            "1",
            "true",
            "yes",
        }:
            return CodingAgentResult(
                ok=False,
                error="high_risk_paths_need_approval",
                data={"high_risk_paths": list(risky), "plan": plan.to_dict()},
            )

        test_report = run_tests_isolated(workspace)
        if test_report.get("env_has_github_token"):
            return CodingAgentResult(ok=False, error="token_leak_to_sandbox")

        if not test_report.get("tests_run"):
            return CodingAgentResult(
                ok=False,
                error=test_report.get("error") or "tests_not_run",
                data={"test_report": redact_report(test_report), "plan": plan.to_dict()},
            )

        if not test_report.get("passed"):
            return CodingAgentResult(
                ok=False,
                error="tests_failed",
                data={
                    "tests_run": True,
                    "tests_passed": False,
                    "draft": False,
                    "merged": False,
                    "pr_url": None,
                    "base_sha": base_sha,
                    "test_report": redact_report(test_report),
                    "changed_files": changed,
                    "tool_calls": tool_calls,
                    "plan": plan.to_dict(),
                    "injection_detected": policy.injection_detected,
                },
            )

        scan = secret_scan_files(workspace, changed)
        if not scan.get("ok"):
            return CodingAgentResult(
                ok=False,
                error="secret_scan_failed",
                data={"scan": scan, "tests_run": True, "tests_passed": True},
            )

        file_contents = collect_diff_files(workspace, changed)
        evidence = redact_report(
            {
                "stdout": test_report.get("stdout"),
                "stderr": test_report.get("stderr"),
                "exit_code": test_report.get("exit_code"),
                "passed": True,
            }
        )

        # Token enters trusted publisher only after gates
        token = (access_token or "").strip()
        env_mock = (os.getenv("AIHUB_INTEGRATIONS_MOCK") or "").lower() in {"1", "true", "yes"}
        use_mock_publish = (
            mock is True
            or (mock is None and (env_mock or token.startswith("gho_mock") or fixture_mode))
            or not token
        )
        if not token and not use_mock_publish:
            return CodingAgentResult(ok=False, error="github_token_required")

        published = await publish_draft_pr(
            owner=owner,
            repo=repo,
            issue_number=issue_number,
            issue_title=policy.scrubbed_title,
            base_branch=base_branch,
            base_sha=base_sha,
            file_contents=file_contents,
            access_token=token or "gho_mock_fixture",
            test_evidence=evidence,
            task_id=task_id,
            risks=[plan.risk],
            mock=use_mock_publish,
        )
        if not published.get("ok"):
            return CodingAgentResult(
                ok=False,
                error=str(published.get("error") or "publish_failed"),
                data=redact_mapping({**published, "tests_run": True, "tests_passed": True}),
            )

        # Hard invariants
        if published.get("merged") or published.get("auto_merge") or published.get("auto_deploy"):
            return CodingAgentResult(ok=False, error="auto_merge_or_deploy_forbidden")
        if not published.get("tests_run") or not published.get("tests_passed"):
            return CodingAgentResult(ok=False, error="publish_without_tests_forbidden")

        data = {
            **published,
            "tests_run": True,
            "tests_passed": True,
            "plan": plan.to_dict(),
            "tool_calls": tool_calls,
            "scan": scan,
            "injection_detected": policy.injection_detected,
            "fixture_mode": fixture_mode,
            "capabilities": {
                "sandbox_tests": True,
                "draft_pr": True,
                "auto_merge": False,
                "auto_deploy": False,
                "llm_codegen": False,  # fixture/deterministic agent only
                "live_clone": False,
            },
        }
        return CodingAgentResult(ok=True, mock=bool(published.get("mock")), data=redact_mapping(data))
    except Exception as exc:  # noqa: BLE001
        return CodingAgentResult(ok=False, error=f"workflow_error:{type(exc).__name__}:{exc}")
    finally:
        if workspace is not None:
            cleanup_workspace(workspace)
