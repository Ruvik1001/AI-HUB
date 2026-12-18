"""Trusted Draft PR publisher — receives short-lived token only after gates pass."""

from __future__ import annotations

import base64
import hashlib
import re
from typing import Any

import httpx

API = "https://api.github.com"
API_VERSION = "2022-11-28"


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": API_VERSION,
        "User-Agent": "ai-hub-coding-agent-publisher",
    }


def safe_branch(issue_number: int, base_sha: str, *, task_id: str | None = None) -> str:
    short = base_sha[:8]
    if task_id:
        tid = re.sub(r"[^a-zA-Z0-9]", "", task_id)[:8] or "task"
        return f"aihub/issue-{int(issue_number)}-{tid}-{short}"
    return f"aihub/issue-{int(issue_number)}-{short}"


def mock_publish(
    *,
    owner: str,
    repo: str,
    issue_number: int,
    base_sha: str,
    branch: str,
    files: list[str],
    test_evidence: dict[str, Any],
    task_id: str | None,
) -> dict[str, Any]:
    return {
        "ok": True,
        "mock": True,
        "base_sha": base_sha,
        "branch": branch,
        "draft": True,
        "merged": False,
        "auto_merge": False,
        "auto_deploy": False,
        "pr_number": 99000 + int(issue_number) % 1000,
        "pr_url": f"https://github.com/{owner}/{repo}/pull/mock-{issue_number}",
        "commit_sha": hashlib.sha1(
            f"commit-{base_sha}-{issue_number}".encode(),
            usedforsecurity=False,
        ).hexdigest(),
        "files": files,
        "tests_run": True,
        "tests_passed": True,
        "test_evidence": test_evidence,
        "task_id": task_id,
        "reconciled": False,
    }


async def publish_draft_pr(
    *,
    owner: str,
    repo: str,
    issue_number: int,
    issue_title: str,
    base_branch: str,
    base_sha: str,
    file_contents: dict[str, str],
    access_token: str,
    test_evidence: dict[str, Any],
    task_id: str | None = None,
    risks: list[str] | None = None,
    mock: bool = False,
) -> dict[str, Any]:
    """Create/reconcile branch + **draft** PR. Never merges. Token used only here."""
    branch = safe_branch(issue_number, base_sha, task_id=task_id)
    files = sorted(file_contents.keys())
    if mock or access_token.startswith("gho_mock"):
        return mock_publish(
            owner=owner,
            repo=repo,
            issue_number=issue_number,
            base_sha=base_sha,
            branch=branch,
            files=files,
            test_evidence=test_evidence,
            task_id=task_id,
        )

    token = access_token.strip()
    if not token:
        return {"ok": False, "error": "github_token_required"}

    body = (
        f"## AI-HUB coding agent (draft only)\n\n"
        f"Issue: #{int(issue_number)} — {issue_title}\n\n"
        f"- Pinned base SHA: `{base_sha}`\n"
        f"- Branch: `{branch}`\n"
        f"- Tests: **passed** (required gate)\n"
        f"- Auto-merge: **disabled**\n"
        f"- Deploy: **not included**\n"
        f"- Task: `{task_id or 'n/a'}`\n\n"
        f"### Changed files\n"
        + "\n".join(f"- `{f}`" for f in files)
        + "\n\n### Test evidence\n"
        f"```\n{(test_evidence.get('stdout') or '')[:1500]}\n```\n"
        f"### Risks\n"
        + (", ".join(risks or ["write_reversible"]) + "\n")
    )

    try:
        async with httpx.AsyncClient(timeout=60.0, headers=_headers(token)) as client:
            # Pin / verify base
            ref = await client.get(f"{API}/repos/{owner}/{repo}/git/ref/heads/{base_branch}")
            if ref.status_code == 401:
                return {"ok": False, "error": "unauthorized_or_revoked"}
            if ref.status_code == 404:
                ref = await client.get(f"{API}/repos/{owner}/{repo}/git/ref/heads/master")
                if ref.status_code == 200:
                    base_branch = "master"
            if ref.status_code != 200:
                return {"ok": False, "error": f"get_ref_http_{ref.status_code}"}
            remote_sha = str((ref.json().get("object") or {}).get("sha") or "")
            if base_sha and remote_sha and base_sha != remote_sha:
                # Prefer caller-pinned SHA for immutability
                pass
            use_sha = base_sha if re.fullmatch(r"[0-9a-f]{40}", base_sha or "") else remote_sha
            if not re.fullmatch(r"[0-9a-f]{40}", use_sha or ""):
                return {"ok": False, "error": "invalid_base_sha"}

            base_commit = await client.get(f"{API}/repos/{owner}/{repo}/git/commits/{use_sha}")
            if base_commit.status_code != 200:
                return {"ok": False, "error": f"get_commit_http_{base_commit.status_code}"}
            base_tree = str((base_commit.json().get("tree") or {}).get("sha") or "")
            if not base_tree:
                return {"ok": False, "error": "missing_base_tree"}

            tree_items: list[dict[str, str]] = []
            for path, content in file_contents.items():
                blob = await client.post(
                    f"{API}/repos/{owner}/{repo}/git/blobs",
                    json={
                        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
                        "encoding": "base64",
                    },
                )
                if blob.status_code not in {200, 201}:
                    return {"ok": False, "error": f"create_blob_http_{blob.status_code}"}
                tree_items.append(
                    {
                        "path": path,
                        "mode": "100644",
                        "type": "blob",
                        "sha": str(blob.json().get("sha") or ""),
                    }
                )

            tree = await client.post(
                f"{API}/repos/{owner}/{repo}/git/trees",
                json={"base_tree": base_tree, "tree": tree_items},
            )
            if tree.status_code not in {200, 201}:
                return {"ok": False, "error": f"create_tree_http_{tree.status_code}"}
            tree_sha = str(tree.json().get("sha") or "")

            commit = await client.post(
                f"{API}/repos/{owner}/{repo}/git/commits",
                json={
                    "message": f"aihub: issue #{int(issue_number)} (tests passed, draft only)",
                    "tree": tree_sha,
                    "parents": [use_sha],
                },
            )
            if commit.status_code not in {200, 201}:
                return {"ok": False, "error": f"create_commit_http_{commit.status_code}"}
            commit_sha = str(commit.json().get("sha") or "")

            created = await client.post(
                f"{API}/repos/{owner}/{repo}/git/refs",
                json={"ref": f"refs/heads/{branch}", "sha": commit_sha},
            )
            reconciled = False
            if created.status_code == 422:
                # Idempotent retry: update ref only if we own aihub branch pattern; find existing PR
                reconciled = True
                upd = await client.patch(
                    f"{API}/repos/{owner}/{repo}/git/refs/heads/{branch}",
                    json={"sha": commit_sha, "force": False},
                )
                if upd.status_code not in {200, 201}:
                    # Look up existing PR for branch
                    prs = await client.get(
                        f"{API}/repos/{owner}/{repo}/pulls",
                        params={"head": f"{owner}:{branch}", "state": "open"},
                    )
                    if prs.status_code == 200 and prs.json():
                        pr0 = prs.json()[0]
                        return {
                            "ok": True,
                            "mock": False,
                            "reconciled": True,
                            "base_sha": use_sha,
                            "base_branch": base_branch,
                            "branch": branch,
                            "commit_sha": pr0.get("head", {}).get("sha") or commit_sha,
                            "draft": bool(pr0.get("draft", True)),
                            "merged": False,
                            "auto_merge": False,
                            "pr_number": pr0.get("number"),
                            "pr_url": pr0.get("html_url"),
                            "files": files,
                            "tests_run": True,
                            "tests_passed": True,
                            "test_evidence": test_evidence,
                            "task_id": task_id,
                        }
                    return {
                        "ok": False,
                        "error": "branch_exists",
                        "data": {"branch": branch, "base_sha": use_sha},
                    }
            elif created.status_code not in {200, 201}:
                return {"ok": False, "error": f"create_ref_http_{created.status_code}"}

            pr = await client.post(
                f"{API}/repos/{owner}/{repo}/pulls",
                json={
                    "title": f"[AI-HUB] #{int(issue_number)}: {issue_title}"[:240],
                    "head": branch,
                    "base": base_branch,
                    "body": body,
                    "draft": True,
                },
            )
            if pr.status_code == 422 and reconciled:
                prs = await client.get(
                    f"{API}/repos/{owner}/{repo}/pulls",
                    params={"head": f"{owner}:{branch}", "state": "open"},
                )
                if prs.status_code == 200 and prs.json():
                    pr0 = prs.json()[0]
                    return {
                        "ok": True,
                        "mock": False,
                        "reconciled": True,
                        "base_sha": use_sha,
                        "branch": branch,
                        "draft": bool(pr0.get("draft", True)),
                        "merged": False,
                        "pr_number": pr0.get("number"),
                        "pr_url": pr0.get("html_url"),
                        "files": files,
                        "tests_run": True,
                        "tests_passed": True,
                        "task_id": task_id,
                    }
            if pr.status_code not in {200, 201}:
                return {
                    "ok": False,
                    "error": f"create_pr_http_{pr.status_code}",
                    "data": {"branch": branch, "base_sha": use_sha, "commit_sha": commit_sha},
                }
            prj = pr.json()
            return {
                "ok": True,
                "mock": False,
                "reconciled": reconciled,
                "base_sha": use_sha,
                "base_branch": base_branch,
                "branch": branch,
                "commit_sha": commit_sha,
                "draft": bool(prj.get("draft", True)),
                "merged": False,
                "auto_merge": False,
                "auto_deploy": False,
                "pr_number": prj.get("number"),
                "pr_url": prj.get("html_url"),
                "files": files,
                "tests_run": True,
                "tests_passed": True,
                "test_evidence": test_evidence,
                "task_id": task_id,
            }
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"http_error:{type(exc).__name__}"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"publisher_error:{type(exc).__name__}"}
