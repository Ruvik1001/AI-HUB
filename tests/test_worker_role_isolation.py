"""Regression: specialized worker pools refuse wrong handlers without claiming."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.regression

from ai_hub_worker.roles import (
    ROLE_AGENT,
    ROLE_ARTIFACT,
    ROLE_CODING,
    ROLE_INTEGRATIONS,
    ROLE_TOOLS,
    handler_allowed,
)


@pytest.mark.parametrize(
    "role,handler,ok",
    [
        (ROLE_ARTIFACT, "artifact.render", True),
        (ROLE_ARTIFACT, "echo", False),
        (ROLE_ARTIFACT, "github_issue_draft_pr", False),
        (ROLE_CODING, "github_issue_draft_pr", True),
        (ROLE_CODING, "coding.run", True),
        (ROLE_CODING, "echo", False),
        (ROLE_INTEGRATIONS, "integration.sync", True),
        (ROLE_INTEGRATIONS, "echo", False),
        (ROLE_TOOLS, "mcp.invoke", True),
        (ROLE_TOOLS, "artifact.render", False),
        (ROLE_AGENT, "echo", True),
        (ROLE_AGENT, "chat.turn", True),
        (ROLE_AGENT, "artifact.render", False),
        (ROLE_AGENT, "github_issue_draft_pr", False),
        (ROLE_AGENT, "integration.sync", False),
    ],
)
def test_handler_allowed_matrix(role: str, handler: str, ok: bool):
    assert handler_allowed(handler, role=role) is ok


def test_all_role_allows_everything():
    assert handler_allowed("anything", role="all") is True
    assert handler_allowed("artifact.x", role="all") is True
