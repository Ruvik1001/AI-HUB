"""Opt-in dual-provider artifact eval — never sends user docs without explicit consent.

Enable with AIHUB_ARTIFACT_PROVIDER_EVAL=1 and provider keys. Records digests only.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from ai_hub_artifact_factory.factory import ArtifactFactory
from ai_hub_artifact_factory.rubric import REQUIRED_ARCHETYPES, score_from_qa


@dataclass
class ProviderEvalRecord:
    provider: str
    model: str
    case_id: str
    archetype: str
    prompt_digest: str
    template_id: str
    ooxml_digest: str
    render_image_digest: str | None
    rubric: dict[str, Any]
    visual_qa_ready: bool
    visual_check_not_performed: bool
    ts: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "case_id": self.case_id,
            "archetype": self.archetype,
            "prompt_digest": self.prompt_digest,
            "template_id": self.template_id,
            "ooxml_digest": self.ooxml_digest,
            "render_image_digest": self.render_image_digest,
            "rubric": self.rubric,
            "visual_qa_ready": self.visual_qa_ready,
            "visual_check_not_performed": self.visual_check_not_performed,
            "ts": self.ts,
            "user_document_sent_to_third_party": False,
        }


def _digest(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]


def run_optin_provider_eval(
    *,
    providers: list[tuple[str, str]] | None = None,
    consent_third_party: bool = False,
) -> dict[str, Any]:
    """Run structural golden-like renders; optionally note two LLM providers.

    Does **not** upload OOXML/PDF to third parties unless ``consent_third_party``
    and ``AIHUB_ARTIFACT_EVAL_ALLOW_UPLOAD=1`` (default: local scores only).
    """
    if os.getenv("AIHUB_ARTIFACT_PROVIDER_EVAL", "").lower() not in {"1", "true", "yes"}:
        return {
            "ok": False,
            "error": "opt_in_required",
            "hint": "Set AIHUB_ARTIFACT_PROVIDER_EVAL=1",
        }
    if consent_third_party and os.getenv("AIHUB_ARTIFACT_EVAL_ALLOW_UPLOAD", "").lower() not in {
        "1",
        "true",
        "yes",
    }:
        return {"ok": False, "error": "third_party_upload_not_allowed"}

    # Default: two supported router names (local scoring only — no network upload)
    provs = providers or [
        ("openai", os.getenv("AIHUB_EVAL_OPENAI_MODEL", "gpt-4.1-mini")),
        ("anthropic", os.getenv("AIHUB_EVAL_ANTHROPIC_MODEL", "claude-sonnet-4-5")),
    ]
    fac = ArtifactFactory(repair=False)
    records: list[dict[str, Any]] = []
    # Minimal archetype samples (synthetic — not customer data)
    samples = [
        (
            "investor_pitch_deck",
            "pptx",
            [
                {"layout": "title", "title": "Pitch", "subtitle": "Eval"},
                {"layout": "bullets", "title": "Why", "bullets": ["A", "B", "C"]},
                {"layout": "closing", "title": "Ask", "cta": "Next"},
            ],
            None,
        ),
        (
            "business_proposal",
            "docx",
            None,
            [
                {"heading": "Offer", "paragraphs": ["Pilot synthetic proposal for provider eval."]},
                {"heading": "Scope", "paragraphs": ["Structural QA only; no user content uploaded."]},
                {"heading": "Acceptance", "paragraphs": ["visual_check_not_performed unless LO present."]},
            ],
        ),
    ]
    prompt = "artifact_eval_v1: score structure only; do not invent metrics"
    for provider, model in provs:
        for archetype, fmt, slides, sections in samples:
            if fmt == "pptx":
                out = fac.create(format="pptx", title=archetype, slides=slides or [], theme={"template_id": "neutral_pro"})
            else:
                out = fac.create(format="docx", title=archetype, sections=sections or [], profile="proposal")
            qa = out.get("qa") or {}
            rubric = score_from_qa(
                kind=fmt,
                qa=qa,
                has_editable_ooxml=bool((out.get("bytes") or b"").startswith(b"PK")),
            )
            rec = ProviderEvalRecord(
                provider=provider,
                model=model,
                case_id=f"eval-{archetype}",
                archetype=archetype,
                prompt_digest=_digest(prompt),
                template_id="neutral_pro",
                ooxml_digest=_digest((out.get("bytes") or b"").hex()[:64] or "empty"),
                render_image_digest=os.getenv("AIHUB_IMAGE_ARTIFACT"),
                rubric=rubric.to_dict(),
                visual_qa_ready=bool(qa.get("visual_qa_ready")),
                visual_check_not_performed=bool(qa.get("visual_check_not_performed")),
            )
            records.append(rec.to_dict())

    missing = [a for a in REQUIRED_ARCHETYPES if a not in {r["archetype"] for r in records}]
    return {
        "ok": True,
        "providers": [p[0] for p in provs],
        "records": records,
        "archetypes_sampled": sorted({r["archetype"] for r in records}),
        "required_archetypes_note": "Full golden suite covers all; this opt-in samples two",
        "missing_in_sample": missing,
        "third_party_upload": False,
        "manifest": json.dumps({"n": len(records)}, sort_keys=True),
    }
