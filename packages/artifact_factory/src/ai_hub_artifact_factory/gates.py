"""Delivery gates for chat orchestration — call counts are interim, not quality proof."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DeckDocGateState:
    pptx_creates: int = 0
    doc_creates: int = 0
    research_fetches: int = 0
    qa_passed: bool | None = None
    qa_score: float | None = None
    last_qa_issues: list[str] = field(default_factory=list)

    def note_tool(self, name: str, args: dict | None = None) -> None:
        args = args or {}
        if name in {"web_fetch", "http_request", "media_fetch", "brand_extract", "media_search"}:
            self.research_fetches += 1
        if name == "doc_create":
            fmt = str(args.get("format") or "").lower()
            self.doc_creates += 1
            if fmt == "pptx":
                self.pptx_creates += 1

    def note_qa(self, report: dict | None) -> None:
        if not report:
            return
        self.qa_passed = bool(report.get("passed"))
        self.qa_score = report.get("score")
        self.last_qa_issues = [
            str(i.get("code")) for i in (report.get("issues") or []) if isinstance(i, dict)
        ]


@dataclass
class GateVerdict:
    ok: bool
    kind: str  # deck | doc | none
    message: str = ""


def evaluate_delivery_gate(
    state: DeckDocGateState,
    *,
    is_deck: bool,
    is_doc: bool,
    claimed_doc: bool,
    has_attachments: bool,
    want_gost: bool = False,
) -> GateVerdict:
    """Interim safety: ensure a file was produced. QA pass is preferred but not required for retry."""
    if is_deck:
        if state.pptx_creates < 2 or state.research_fetches < 1:
            return GateVerdict(
                ok=False,
                kind="deck",
                message=(
                    "DECK DELIVERY GATE — too early "
                    f"(doc_create pptx={state.pptx_creates}, research={state.research_fetches}). "
                    "Continue: research/brand if needed, then doc_create(pptx) FINAL. "
                    "Call counts are not quality proof — fix QA issues if returned."
                ),
            )
        if state.qa_passed is False:
            issues = ", ".join(state.last_qa_issues[:8]) or "see qa report"
            return GateVerdict(
                ok=False,
                kind="deck",
                message=(
                    f"DECK QA GATE FAILED (score={state.qa_score}). Issues: {issues}. "
                    "Apply repair hints and doc_create again."
                ),
            )
        return GateVerdict(ok=True, kind="deck")

    if (is_doc or claimed_doc) and (state.doc_creates < 1 or not has_attachments):
        gost_hint = (
            "format=gost_docx with meta and sections"
            if want_gost
            else "format=md or docx with full content/sections"
        )
        return GateVerdict(
            ok=False,
            kind="doc",
            message=(
                "DOC DELIVERABLE GATE — no attached file. "
                f"doc_create={state.doc_creates}, attachments={int(has_attachments)}. "
                f"Call doc_create NOW ({gost_hint})."
            ),
        )
    return GateVerdict(ok=True, kind="doc" if is_doc else "none")
