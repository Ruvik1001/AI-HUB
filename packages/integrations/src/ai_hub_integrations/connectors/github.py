"""GitHub connector — OAuth + REST ops + webhook normalize (mockable)."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

import httpx

from ai_hub_integrations.contracts import (
    CapabilityManifest,
    ConnectorCapability,
    ConnectorContext,
    ConnectorOp,
    ConnectorReadiness,
    NormalizedExternalItem,
    OpResult,
)
from ai_hub_integrations.oauth_flow import build_authorize_url
from ai_hub_integrations.webhook_security import github_signature_ok

PROVIDER = "github"
API = "https://api.github.com"
AUTHZ = "https://github.com/login/oauth/authorize"
TOKEN = "https://github.com/login/oauth/access_token"
REVOKE = "https://api.github.com/applications"  # client_id/token DELETE


class GitHubConnector:
    def __init__(self, *, mock: bool | None = None) -> None:
        env_mock = os.getenv("AIHUB_INTEGRATIONS_MOCK", "").lower() in {"1", "true", "yes"}
        self.mock = env_mock if mock is None else mock
        self.client_id = os.getenv("GITHUB_OAUTH_CLIENT_ID", "mock-github-client")
        self.client_secret = os.getenv("GITHUB_OAUTH_CLIENT_SECRET", "mock-github-secret")

    def manifest(self) -> CapabilityManifest:
        return CapabilityManifest(
            provider_id=PROVIDER,
            version="1.0.0",
            display_name="GitHub",
            auth_type="oauth2" if not self.mock else "mock",
            oauth_authorize_url=AUTHZ,
            oauth_token_url=TOKEN,
            oauth_revoke_url=REVOKE,
            required_scopes=("read:user", "repo"),
            optional_scopes=("workflow",),
            capabilities=(
                ConnectorCapability.LIST,
                ConnectorCapability.READ,
                ConnectorCapability.CREATE,
                ConnectorCapability.WEBHOOKS,
                ConnectorCapability.SYNC,
            ),
            operations=(
                ConnectorOp.LIST_REPOS,
                ConnectorOp.LIST_ISSUES,
                ConnectorOp.READ_ISSUE,
                ConnectorOp.CREATE_ISSUE,
                ConnectorOp.LIST_PRS,
                ConnectorOp.READ_PR,
                ConnectorOp.CREATE_PR,
                ConnectorOp.LIST_CHECKS,
                ConnectorOp.HEALTH,
            ),
            write_ops_require_approval=(ConnectorOp.CREATE_ISSUE, ConnectorOp.CREATE_PR),
            webhook_events=("issues", "pull_request", "check_run", "push"),
            retention_days_default=90,
            notes="Create issue/PR requires Hub approval. Tokens never sent to LLM.",
            readiness=ConnectorReadiness.BETA,
            category="repository",
            live_e2e="not_run",
            mock_e2e="pass",
        )

    async def authorize_url(
        self,
        *,
        state: str,
        redirect_uri: str,
        scopes: list[str],
        code_challenge: str | None = None,
    ) -> str:
        return build_authorize_url(
            AUTHZ,
            client_id=self.client_id,
            redirect_uri=redirect_uri,
            state=state,
            scopes=scopes or list(self.manifest().required_scopes),
            code_challenge=code_challenge,
        )

    async def exchange_code(
        self, *, code: str, redirect_uri: str, code_verifier: str | None = None
    ) -> dict[str, Any]:
        if self.mock or code.startswith("mock_"):
            return {
                "access_token": f"gho_mock_{code}",
                "refresh_token": None,
                "token_type": "bearer",
                "scope": " ".join(self.manifest().required_scopes),
                "account_id": "mock-user",
                "login": "mock-user",
                "expires_at": None,
            }
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.post(
                TOKEN,
                headers={"Accept": "application/json"},
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": code,
                    "redirect_uri": redirect_uri,
                    **({"code_verifier": code_verifier} if code_verifier else {}),
                },
            )
            r.raise_for_status()
            data = r.json()
            if "error" in data:
                raise ValueError(data.get("error_description") or data["error"])
            login = None
            async with httpx.AsyncClient(timeout=20.0) as c2:
                me = await c2.get(
                    f"{API}/user",
                    headers={"Authorization": f"Bearer {data['access_token']}", "Accept": "application/vnd.github+json"},
                )
                if me.status_code == 200:
                    login = me.json().get("login")
            return {
                "access_token": data["access_token"],
                "refresh_token": data.get("refresh_token"),
                "token_type": data.get("token_type") or "bearer",
                "scope": data.get("scope") or "",
                "account_id": login,
                "login": login,
                "expires_at": None,
            }

    async def refresh(self, *, refresh_token: str) -> dict[str, Any]:
        if self.mock or refresh_token.startswith("gho_mock"):
            return {
                "access_token": refresh_token.replace("refresh", "access") if "refresh" in refresh_token else f"{refresh_token}_refreshed",
                "refresh_token": refresh_token,
                "scope": " ".join(self.manifest().required_scopes),
                "account_id": "mock-user",
            }
        # GitHub user-to-server tokens typically don't refresh; App tokens do
        raise ValueError("github_refresh_unsupported_for_this_token_type")

    async def revoke(self, *, token: str) -> bool:
        if self.mock or token.startswith("gho_mock"):
            return True
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.delete(
                f"{REVOKE}/{quote(self.client_id)}/token",
                auth=(self.client_id, self.client_secret),
                json={"access_token": token},
            )
            return r.status_code in {204, 200}

    async def execute(self, ctx: ConnectorContext, op: ConnectorOp, args: dict[str, Any]) -> OpResult:
        m = self.manifest()
        needs_approval = op in m.write_ops_require_approval
        if needs_approval and not args.get("_approved"):
            return OpResult(
                ok=False,
                requires_approval=True,
                error="approval_required",
                data={"op": op.value, "args_safe": {k: v for k, v in args.items() if not str(k).startswith("_")}},
            )
        if op == ConnectorOp.HEALTH:
            return OpResult(ok=True, data={"provider": PROVIDER, "mock": self.mock or ctx.mock})

        if self.mock or ctx.mock or (ctx.access_token or "").startswith("gho_mock"):
            return self._mock_execute(op, args)

        headers = {
            "Authorization": f"Bearer {ctx.access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        try:
            async with httpx.AsyncClient(timeout=40.0, headers=headers) as client:
                if op == ConnectorOp.LIST_REPOS:
                    r = await client.get(f"{API}/user/repos", params={"per_page": int(args.get("limit") or 30)})
                    if r.status_code == 401:
                        return OpResult(ok=False, reauth_required=True, error="unauthorized")
                    if r.status_code == 403 and r.headers.get("X-RateLimit-Remaining") == "0":
                        return OpResult(ok=False, rate_limited=True, retry_after_sec=60.0, error="rate_limited")
                    r.raise_for_status()
                    repos = [
                        {"full_name": x.get("full_name"), "private": x.get("private"), "url": x.get("html_url")}
                        for x in r.json()
                    ]
                    return OpResult(ok=True, data={"repos": repos})
                if op == ConnectorOp.LIST_ISSUES:
                    owner, repo = _owner_repo(args)
                    r = await client.get(
                        f"{API}/repos/{owner}/{repo}/issues",
                        params={"state": args.get("state") or "open", "per_page": int(args.get("limit") or 20)},
                    )
                    r.raise_for_status()
                    items = [
                        {"number": i.get("number"), "title": i.get("title"), "url": i.get("html_url"), "state": i.get("state")}
                        for i in r.json()
                        if "pull_request" not in i
                    ]
                    return OpResult(ok=True, data={"issues": items})
                if op == ConnectorOp.READ_ISSUE:
                    owner, repo = _owner_repo(args)
                    num = int(args["number"])
                    r = await client.get(f"{API}/repos/{owner}/{repo}/issues/{num}")
                    r.raise_for_status()
                    i = r.json()
                    return OpResult(
                        ok=True,
                        data={
                            "number": i.get("number"),
                            "title": i.get("title"),
                            "body": (i.get("body") or "")[:8000],
                            "url": i.get("html_url"),
                            "state": i.get("state"),
                        },
                    )
                if op == ConnectorOp.CREATE_ISSUE:
                    owner, repo = _owner_repo(args)
                    r = await client.post(
                        f"{API}/repos/{owner}/{repo}/issues",
                        json={"title": args["title"], "body": args.get("body") or ""},
                    )
                    r.raise_for_status()
                    i = r.json()
                    return OpResult(
                        ok=True,
                        data={"number": i.get("number"), "url": i.get("html_url")},
                        idempotency_key=args.get("idempotency_key"),
                    )
                if op == ConnectorOp.LIST_PRS:
                    owner, repo = _owner_repo(args)
                    r = await client.get(
                        f"{API}/repos/{owner}/{repo}/pulls",
                        params={"state": args.get("state") or "open", "per_page": int(args.get("limit") or 20)},
                    )
                    r.raise_for_status()
                    return OpResult(
                        ok=True,
                        data={
                            "prs": [
                                {"number": p.get("number"), "title": p.get("title"), "url": p.get("html_url")}
                                for p in r.json()
                            ]
                        },
                    )
                if op == ConnectorOp.READ_PR:
                    owner, repo = _owner_repo(args)
                    num = int(args["number"])
                    r = await client.get(f"{API}/repos/{owner}/{repo}/pulls/{num}")
                    r.raise_for_status()
                    p = r.json()
                    return OpResult(
                        ok=True,
                        data={
                            "number": p.get("number"),
                            "title": p.get("title"),
                            "body": (p.get("body") or "")[:8000],
                            "url": p.get("html_url"),
                            "state": p.get("state"),
                            "merged": p.get("merged"),
                        },
                    )
                if op == ConnectorOp.CREATE_PR:
                    owner, repo = _owner_repo(args)
                    draft = bool(args.get("draft", False))
                    r = await client.post(
                        f"{API}/repos/{owner}/{repo}/pulls",
                        json={
                            "title": args["title"],
                            "head": args["head"],
                            "base": args.get("base") or "main",
                            "body": args.get("body") or "",
                            "draft": draft,
                        },
                    )
                    r.raise_for_status()
                    p = r.json()
                    return OpResult(
                        ok=True,
                        data={
                            "number": p.get("number"),
                            "url": p.get("html_url"),
                            "draft": bool(p.get("draft", draft)),
                            "merged": False,
                        },
                    )
                if op == ConnectorOp.LIST_CHECKS:
                    owner, repo = _owner_repo(args)
                    ref = args.get("ref") or "HEAD"
                    r = await client.get(f"{API}/repos/{owner}/{repo}/commits/{quote(str(ref))}/check-runs")
                    r.raise_for_status()
                    runs = r.json().get("check_runs") or []
                    return OpResult(
                        ok=True,
                        data={
                            "checks": [
                                {"name": c.get("name"), "status": c.get("status"), "conclusion": c.get("conclusion")}
                                for c in runs
                            ]
                        },
                    )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 401:
                return OpResult(ok=False, reauth_required=True, error="unauthorized")
            return OpResult(ok=False, error=f"http_{exc.response.status_code}")
        except Exception as exc:  # noqa: BLE001
            return OpResult(ok=False, error=str(exc))
        return OpResult(ok=False, error=f"unsupported_op:{op.value}")

    def _mock_execute(self, op: ConnectorOp, args: dict[str, Any]) -> OpResult:
        if op == ConnectorOp.LIST_REPOS:
            return OpResult(ok=True, data={"repos": [{"full_name": "acme/demo", "private": False, "url": "https://github.com/acme/demo"}]})
        if op == ConnectorOp.LIST_ISSUES:
            return OpResult(
                ok=True,
                data={"issues": [{"number": 1, "title": "Mock issue", "url": "https://github.com/acme/demo/issues/1", "state": "open"}]},
            )
        if op == ConnectorOp.READ_ISSUE:
            return OpResult(ok=True, data={"number": int(args.get("number") or 1), "title": "Mock issue", "body": "body", "url": "https://github.com/acme/demo/issues/1", "state": "open"})
        if op == ConnectorOp.CREATE_ISSUE:
            return OpResult(ok=True, data={"number": 42, "url": "https://github.com/acme/demo/issues/42"}, idempotency_key=args.get("idempotency_key"))
        if op == ConnectorOp.LIST_PRS:
            return OpResult(ok=True, data={"prs": [{"number": 7, "title": "Mock PR", "url": "https://github.com/acme/demo/pull/7"}]})
        if op == ConnectorOp.READ_PR:
            return OpResult(ok=True, data={"number": 7, "title": "Mock PR", "body": "", "url": "https://github.com/acme/demo/pull/7", "state": "open", "merged": False})
        if op == ConnectorOp.CREATE_PR:
            draft = bool(args.get("draft", False))
            return OpResult(
                ok=True,
                data={
                    "number": 99,
                    "url": "https://github.com/acme/demo/pull/99",
                    "draft": draft,
                    "merged": False,
                },
            )
        if op == ConnectorOp.LIST_CHECKS:
            return OpResult(ok=True, data={"checks": [{"name": "ci", "status": "completed", "conclusion": "success"}]})
        return OpResult(ok=False, error=f"unsupported_op:{op.value}")

    def verify_webhook(self, *, headers: dict[str, str], body: bytes, secret: str) -> tuple[bool, str | None]:
        sig = headers.get("X-Hub-Signature-256") or headers.get("x-hub-signature-256") or ""
        delivery = headers.get("X-GitHub-Delivery") or headers.get("x-github-delivery")
        if self.mock and (secret == "mock" or not secret):
            return True, delivery or "mock-delivery"
        ok = github_signature_ok(body=body, signature_header=sig, secret=secret)
        return ok, delivery

    def normalize_webhook(self, *, event_type: str, payload: dict[str, Any]) -> NormalizedExternalItem | None:
        et = (event_type or "").lower()
        action = str(payload.get("action") or "")
        repo = (payload.get("repository") or {}).get("full_name") or ""
        if et == "issues":
            issue = payload.get("issue") or {}
            num = issue.get("number")
            if num is None:
                return None
            return NormalizedExternalItem(
                provider=PROVIDER,
                external_id=f"{repo}#issue-{num}",
                kind="issue",
                title=str(issue.get("title") or f"Issue {num}"),
                body=(issue.get("body") or "")[:4000],
                url=issue.get("html_url"),
                status=issue.get("state"),
                owner=(issue.get("user") or {}).get("login"),
                risk="read",
                acceptance=[f"Triage GitHub issue {repo}#{num} ({action})"],
                raw_refs={"repo": repo, "number": num, "action": action},
            )
        if et == "pull_request":
            pr = payload.get("pull_request") or {}
            num = pr.get("number")
            if num is None:
                return None
            return NormalizedExternalItem(
                provider=PROVIDER,
                external_id=f"{repo}#pr-{num}",
                kind="pr",
                title=str(pr.get("title") or f"PR {num}"),
                body=(pr.get("body") or "")[:4000],
                url=pr.get("html_url"),
                status=pr.get("state"),
                owner=(pr.get("user") or {}).get("login"),
                risk="write_reversible",
                acceptance=[f"Review PR {repo}#{num}"],
                raw_refs={"repo": repo, "number": num, "action": action},
            )
        if et in {"check_run", "check_suite"}:
            name = (payload.get("check_run") or payload.get("check_suite") or {}).get("name") or "check"
            return NormalizedExternalItem(
                provider=PROVIDER,
                external_id=f"{repo}#check-{payload.get('check_run', {}).get('id') or payload.get('check_suite', {}).get('id')}",
                kind="notification",
                title=f"Check {name} on {repo}",
                status=str((payload.get("check_run") or {}).get("conclusion") or ""),
                risk="read",
                raw_refs={"repo": repo, "event": et},
            )
        return None


def _owner_repo(args: dict[str, Any]) -> tuple[str, str]:
    if args.get("full_name") and "/" in str(args["full_name"]):
        o, r = str(args["full_name"]).split("/", 1)
        return o, r
    return str(args["owner"]), str(args["repo"])
