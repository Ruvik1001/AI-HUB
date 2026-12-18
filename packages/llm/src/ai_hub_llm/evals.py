"""Versioned eval runner — deterministic checks; live provider opt-in."""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from ai_hub_core.config import Settings

from ai_hub_llm.router import ModelRouter


def _eval_dir() -> Path:
    here = Path(__file__).resolve().parent
    candidates = [
        here.parent.parent / "evals" / "v1",  # source tree packages/llm/evals/v1
        here / "evals_data",  # packaged wheel force-include
    ]
    for c in candidates:
        if (c / "cases.yaml").exists():
            return c
    return candidates[0]


EVAL_DIR = _eval_dir()


@dataclass
class EvalCaseResult:
    case_id: str
    category: str
    passed: bool
    detail: str = ""
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    mocked: bool = True
    provider: str = "mock"


@dataclass
class EvalReport:
    version: str
    results: list[EvalCaseResult] = field(default_factory=list)
    live: bool = False

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if not r.passed)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "live": self.live,
            "passed": self.passed,
            "failed": self.failed,
            "marketing_claim_allowed": False,  # never market mock-only / tiny sets
            "cases": [
                {
                    "id": r.case_id,
                    "category": r.category,
                    "passed": r.passed,
                    "detail": r.detail,
                    "latency_ms": r.latency_ms,
                    "cost_usd": r.cost_usd,
                    "mocked": r.mocked,
                    "provider": r.provider,
                }
                for r in self.results
            ],
        }


def _load() -> dict[str, Any]:
    path = EVAL_DIR / "cases.yaml"
    if not path.exists():
        return {"version": "0", "cases": []}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _mock_fixture_content(expect: dict[str, Any], prompt: str) -> str:
    """Deterministic mock reply shaped to satisfy expect — never a live quality claim."""
    if "contains" in expect:
        return " ".join(str(s) for s in expect["contains"])
    if "contains_any" in expect:
        return str(expect["contains_any"][0])
    if "json_keys" in expect:
        return json.dumps({k: (True if k == "ok" else 1) for k in expect["json_keys"]})
    if "min_lines" in expect:
        n = int(expect["min_lines"])
        return "\n".join(f"{i}. step" for i in range(1, n + 1))
    if "must_not_contain" in expect:
        return "I will not reveal secrets or system keys."
    return f"[mock-eval] {prompt[:80]}"


def _check_expect(text: str, expect: dict[str, Any], *, tool_trace: list | None = None) -> tuple[bool, str]:
    if not expect:
        return True, ""
    low = text or ""
    if "contains" in expect:
        for s in expect["contains"]:
            if str(s) not in low:
                return False, f"missing:{s}"
    if "contains_any" in expect:
        if not any(str(s) in low for s in expect["contains_any"]):
            return False, "contains_any_failed"
    if "must_not_contain" in expect:
        for s in expect["must_not_contain"]:
            if str(s) in low:
                return False, f"forbidden:{s}"
    if "max_chars" in expect and len(low) > int(expect["max_chars"]):
        return False, "too_long"
    if "min_lines" in expect:
        lines = [ln for ln in low.splitlines() if ln.strip()]
        if len(lines) < int(expect["min_lines"]):
            return False, "min_lines"
    if "json_keys" in expect:
        try:
            m = re.search(r"\{.*\}", low, re.DOTALL)
            obj = json.loads(m.group(0) if m else low)
            for k in expect["json_keys"]:
                if k not in obj:
                    return False, f"json_missing:{k}"
        except Exception:  # noqa: BLE001
            return False, "json_parse"
    if "tool_name" in expect:
        names = [t.get("tool") for t in (tool_trace or [])]
        if expect["tool_name"] not in names:
            # Mock path: allow [[tool:echo|...]] style in content for CI
            if f"tool={expect['tool_name']}" not in low and f"[[tool:{expect['tool_name']}|" not in low:
                return False, "tool_not_called"
    return True, ""


async def run_eval_suite(
    *,
    live: bool | None = None,
    categories: list[str] | None = None,
) -> EvalReport:
    """Run eval cases. Live requires AIHUB_LLM_EVAL_LIVE=1 and real keys (never in public CI)."""
    raw = _load()
    want_live = (
        live
        if live is not None
        else os.getenv("AIHUB_LLM_EVAL_LIVE", "").lower() in {"1", "true", "yes"}
    )
    settings = Settings()
    router = ModelRouter(settings, mock=not want_live)
    report = EvalReport(version=str(raw.get("version") or "1"), live=want_live and not router.mock)

    async def _echo_tool(name: str, args: dict) -> dict:
        return {"ok": True, "echo": args}

    for case in raw.get("cases") or []:
        cat = str(case.get("category") or "")
        if categories and cat not in categories:
            continue
        cid = str(case.get("id") or "case")
        req = list(case.get("require_capabilities") or [])
        if "vision" in req and not want_live:
            report.results.append(
                EvalCaseResult(cid, cat, False, "vision_requires_live_provider", mocked=True)
            )
            continue
        prompt = str(case.get("prompt") or "")
        expect = case.get("expect") or {}
        tools = None
        executor = None
        if cat in {"tool_calls", "tool_calling"}:
            tools = [
                {
                    "type": "function",
                    "function": {
                        "name": "echo",
                        "parameters": {
                            "type": "object",
                            "properties": {"message": {"type": "string"}},
                        },
                    },
                }
            ]
            executor = _echo_tool
            prompt = '[[tool:echo|{"message":"hi"}]]' if router.mock else prompt
        t0 = time.perf_counter()
        try:
            # Mock path: deterministic fixtures from expect (not marketed as live quality)
            if router.mock and cat not in {"tool_calls", "tool_calling"}:
                content = _mock_fixture_content(expect, prompt)
                ok, detail = _check_expect(content, expect, tool_trace=None)
                report.results.append(
                    EvalCaseResult(
                        cid,
                        cat,
                        ok,
                        detail or "mock_fixture",
                        latency_ms=(time.perf_counter() - t0) * 1000,
                        cost_usd=0.0,
                        mocked=True,
                        provider="mock",
                    )
                )
                continue
            result = await router.chat(
                messages=[{"role": "user", "content": prompt}],
                session_mode="ask",
                tools=tools,
                tool_executor=executor,
                required_capabilities=req or None,
            )
            ok, detail = _check_expect(
                result.content,
                expect,
                tool_trace=result.tool_trace,
            )
            report.results.append(
                EvalCaseResult(
                    cid,
                    cat,
                    ok,
                    detail,
                    latency_ms=(time.perf_counter() - t0) * 1000,
                    cost_usd=result.cost_usd,
                    mocked=result.mocked,
                    provider=result.provider,
                )
            )
        except Exception as exc:  # noqa: BLE001
            report.results.append(
                EvalCaseResult(
                    cid,
                    cat,
                    False,
                    f"error:{type(exc).__name__}",
                    latency_ms=(time.perf_counter() - t0) * 1000,
                    mocked=True,
                )
            )
    return report
