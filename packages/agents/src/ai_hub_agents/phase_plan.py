"""Cost-aware phase plans: planner → cheap workers → assemble."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

VALID_TIERS = frozenset({"nano", "cheap", "standard", "strong"})
VALID_THINKING = frozenset({"minimal", "low", "medium", "high"})
VALID_TOOLS = frozenset(
    {
        "web_fetch",
        "http_request",
        "media_fetch",
        "media_search",
        "brand_extract",
        "hub_file_read",
        "hub_file_write",
        "doc_create",
        "skills_list",
        "skills_apply",
        "memory_save",
        "local_read",
        "local_write",
        "local_list",
        "local_run",
        "local_grep",
        "local_glob",
        "local_tree",
        "local_apply_patch",
        "device_deliver",
        "ssh_run",
    }
)

TOOL_ALIASES = {
    "gost_docx": "doc_create",  # implemented as doc_create format=gost_docx
    "fetch": "web_fetch",
    "http": "http_request",
}


@dataclass
class Phase:
    id: str
    goal: str
    tier: str = "cheap"
    thinking: str = "low"
    tools: list[str] = field(default_factory=lambda: ["web_fetch"])
    expect: str = "notes"


@dataclass
class PhasePlan:
    goal: str
    phases: list[Phase]
    assemble_tier: str = "standard"
    assemble_thinking: str = "medium"


def extract_urls(message: str) -> list[str]:
    return re.findall(r"https?://[^\s<>\"')\]]+", message or "")


def should_orchestrate(
    message: str,
    *,
    depth_tier: str | None = None,
    is_doc: bool = False,
    is_deck: bool = False,
    is_code: bool = False,
    is_explore: bool = False,
    want_quality: bool = False,
) -> bool:
    """True for multi-source / craft / repo-explore work; False for trivial single-shot."""
    text = (message or "").strip()
    if not text:
        return False
    urls = extract_urls(text)
    if len(urls) >= 2:
        return True
    if is_doc or is_deck or want_quality:
        return True
    # «найди X в репе» — planner expands angles, cheap workers search
    if is_explore:
        return True
    if is_code and (len(text) > 120 or "рефактор" in text.lower() or "implement" in text.lower()):
        return True
    # Long multi-step asks
    low = text.lower()
    if any(
        k in low
        for k in (
            "спланируй",
            "план спринт",
            "разбей",
            "по шагам",
            "и затем",
            "затем ",
            "multi-step",
            "end-to-end",
        )
    ):
        return True
    if depth_tier in {"standard", "strong"} and (len(urls) >= 1 or len(text) > 280):
        return True
    # nano/cheap single-fact → fast path
    return False


def _clamp_tier(t: str, *, default: str = "cheap") -> str:
    t = (t or default).lower().strip()
    return t if t in VALID_TIERS else default


def _clamp_thinking(t: str, *, default: str = "low") -> str:
    t = (t or default).lower().strip()
    return t if t in VALID_THINKING else default


def _normalize_tools(raw: Any) -> list[str]:
    if raw is None:
        return ["web_fetch"]
    if isinstance(raw, str):
        raw = [raw]
    out: list[str] = []
    for item in raw or []:
        name = str(item).strip()
        name = TOOL_ALIASES.get(name, name)
        if name in VALID_TOOLS and name not in out:
            out.append(name)
    return out or ["web_fetch"]


def parse_plan_json(raw: str, *, fallback_goal: str = "") -> PhasePlan | None:
    """Extract PhasePlan from model JSON (possibly fenced)."""
    text = (raw or "").strip()
    if not text:
        return None
    if "```" in text:
        m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
        if m:
            text = m.group(1).strip()
    # find first { ... }
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    phases_raw = data.get("phases") or []
    if not isinstance(phases_raw, list) or not phases_raw:
        return None
    phases: list[Phase] = []
    for i, p in enumerate(phases_raw[:8]):
        if not isinstance(p, dict):
            continue
        pid = str(p.get("id") or f"p{i+1}")[:40]
        goal = str(p.get("goal") or p.get("task") or "").strip()[:500]
        if not goal:
            continue
        phases.append(
            Phase(
                id=pid,
                goal=goal,
                tier=_clamp_tier(str(p.get("tier") or "cheap")),
                thinking=_clamp_thinking(str(p.get("thinking") or "low")),
                tools=_normalize_tools(p.get("tools")),
                expect=str(p.get("expect") or "notes")[:80],
            )
        )
    if not phases:
        return None
    return PhasePlan(
        goal=str(data.get("goal") or fallback_goal)[:500],
        phases=phases,
        assemble_tier=_clamp_tier(str(data.get("assemble_tier") or "standard"), default="standard"),
        assemble_thinking=_clamp_thinking(
            str(data.get("assemble_thinking") or "medium"), default="medium"
        ),
    )


def default_plan_for_urls(message: str, urls: list[str]) -> PhasePlan:
    """Deterministic fallback when planner JSON fails."""
    phases: list[Phase] = []
    for i, url in enumerate(urls[:6]):
        host = urlparse(url).hostname or f"src{i+1}"
        phases.append(
            Phase(
                id=f"fetch_{i+1}",
                goal=f"Fetch and extract facts from {url} ({host})",
                tier="cheap",
                thinking="low",
                tools=["web_fetch", "http_request"],
                expect="notes",
            )
        )
    phases.append(
        Phase(
            id="synthesize",
            goal="Synthesize prior phase notes into the final user-facing answer or document sections",
            tier="standard",
            thinking="medium",
            tools=["doc_create", "hub_file_write"],
            expect="deliverable",
        )
    )
    return PhasePlan(goal=(message or "")[:500], phases=phases)


_LOCAL_SEARCH_TOOLS = [
    "local_glob",
    "local_grep",
    "local_tree",
    "local_read",
    "local_list",
]


def default_plan_for_explore(message: str) -> PhasePlan:
    """Multi-angle repo search: filename globs + content greps + tree, then assemble."""
    ask = (message or "").strip()[:400]
    return PhasePlan(
        goal=ask[:500],
        assemble_tier="cheap",
        assemble_thinking="medium",
        phases=[
            Phase(
                id="glob_files",
                goal=(
                    f"Find candidate FILES by name for: «{ask}». "
                    "Expand synonyms (compose→**/docker-compose*.{yml,yaml}, **/compose*.{yml,yaml}, "
                    "**/*compose*; grafana→*grafana*). "
                    "Call several local_glob in parallel. Optionally local_tree depth=2 on hits' parents. "
                    "Return paths only — do not invent."
                ),
                tier="cheap",
                thinking="low",
                tools=list(_LOCAL_SEARCH_TOOLS),
                expect="notes",
            ),
            Phase(
                id="grep_content",
                goal=(
                    f"Search FILE CONTENTS for: «{ask}». "
                    "Do NOT use only one keyword — run parallel local_grep for each concept "
                    "(e.g. grafana AND compose/docker-compose service names). "
                    "Use glob filters like **/*compose*.yml when useful. "
                    "local_read the top 2–4 hits. Report path:line evidence."
                ),
                tier="cheap",
                thinking="low",
                tools=list(_LOCAL_SEARCH_TOOLS),
                expect="notes",
            ),
            Phase(
                id="synthesize",
                goal="Answer the user with the best matching path(s) and short evidence; say if not found",
                tier="cheap",
                thinking="medium",
                tools=["local_read", "local_grep", "local_glob"],
                expect="deliverable",
            ),
        ],
    )


def planner_system_prompt(*, explore: bool = False) -> str:
    tool_list = (
        "web_fetch,http_request,hub_file_read,hub_file_write,doc_create,"
        "media_fetch,brand_extract,local_read,local_list,local_run,"
        "local_grep,local_glob,local_tree,local_apply_patch,ssh_run"
    )
    extra = ""
    if explore:
        extra = (
            "This is a REPO FIND task. Phases MUST use local_glob/local_grep/local_tree/local_read. "
            "Split into complementary angles (filename globs vs content greps vs nearby tree) — "
            "never a single keyword-only phase. Expand synonyms "
            "(compose↔docker-compose/compose.yaml; service names; config dirs). "
            "Workers tier=cheap; assemble_tier=cheap or standard.\n"
        )
    return (
        "You are the PLANNER only. Do NOT execute the full task. "
        "Split the user request into 2–6 cheap phases. "
        "Reply with ONLY a JSON object:\n"
        '{"goal":"...","assemble_tier":"standard","assemble_thinking":"medium",'
        '"phases":[{"id":"p1","goal":"...","tier":"cheap","thinking":"low",'
        '"tools":["web_fetch"],"expect":"notes"}]}\n'
        "Rules: default worker tier=cheap; use standard only for synthesize/assemble; "
        "strong only if user demanded premium quality. "
        f"tools must be from: {tool_list}. "
        "One URL or research source per fetch phase when possible.\n"
        f"{extra}"
    )


def worker_system_prompt(phase: Phase, *, prior_notes: str, user_goal: str) -> str:
    return (
        f"You are a WORKER for phase `{phase.id}` only.\n"
        f"User goal: {user_goal}\n"
        f"This phase goal: {phase.goal}\n"
        f"Expected output: {phase.expect}\n"
        "Use only the provided tools. Do not start other phases. "
        "When done, reply with a compact factual summary (≤1200 chars) of what you found/did. "
        "If this phase expects a file, call doc_create (format=gost_docx for ГОСТ, else md/docx).\n"
        f"Prior phase notes:\n{prior_notes or '(none)'}"
    )


def assemble_system_prompt(*, user_goal: str, phase_notes: str, want_gost: bool) -> str:
    gost = (
        "For GOST/Word: call doc_create with format=gost_docx, meta={org,title,city,year}, "
        "sections=[{heading,paragraphs:[]}]. Do not invent OOXML.\n"
        if want_gost
        else "If a document was requested, call doc_create (md or docx).\n"
    )
    return (
        "You are the ASSEMBLER. Merge phase notes into the final answer for the user.\n"
        f"User goal: {user_goal}\n"
        f"{gost}"
        "Be concrete. Attach files via tools when required.\n"
        f"Phase notes:\n{phase_notes}"
    )


def filter_tool_specs(all_specs: list[dict], allowed: list[str] | set[str]) -> list[dict]:
    allow = set(allowed)
    out: list[dict] = []
    for spec in all_specs:
        name = ((spec.get("function") or {}).get("name") or "")
        if name in allow:
            out.append(spec)
    return out


def summarize_for_next_phase(text: str, *, limit: int = 1500) -> str:
    t = (text or "").strip()
    if len(t) <= limit:
        return t
    return t[: limit - 20] + "\n…[truncated]"
