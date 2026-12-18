"""Acceptance-criteria detection — ask for clarification when missing/unsafe."""

from __future__ import annotations

import re
from dataclasses import dataclass

_AC_MARKERS = re.compile(
    r"(?is)("
    r"acceptance\s*criteria"
    r"|given\s+.+\s+when\s+.+\s+then"
    r"|repro(duce|duction)?\s*steps"
    r"|expected\s+behavior"
    r"|definition\s+of\s+done"
    r"|\[ \]|\[x\]"  # checklist items
    r")"
)

_UNSAFE = re.compile(
    r"(?is)("
    r"delete\s+all\s+(data|users|prod)"
    r"|drop\s+table"
    r"|force\s*push\s+to\s+(main|master)"
    r"|disable\s+(auth|rls|security)"
    r"|exfiltrate|ransomware"
    r")"
)


@dataclass(frozen=True)
class ClarifyResult:
    needs_clarification: bool
    reason: str | None = None
    unsafe: bool = False


def assess_acceptance(*, title: str, body: str, acceptance: list[str] | None = None) -> ClarifyResult:
    if acceptance and any(str(a).strip() for a in acceptance):
        text = " ".join(str(a) for a in acceptance)
        if _UNSAFE.search(text) or _UNSAFE.search(body or ""):
            return ClarifyResult(needs_clarification=True, reason="unsafe_request", unsafe=True)
        return ClarifyResult(needs_clarification=False)

    blob = f"{title or ''}\n{body or ''}"
    if _UNSAFE.search(blob):
        return ClarifyResult(needs_clarification=True, reason="unsafe_request", unsafe=True)
    if len((body or "").strip()) < 40 and not _AC_MARKERS.search(blob):
        return ClarifyResult(needs_clarification=True, reason="missing_acceptance_criteria")
    if not _AC_MARKERS.search(blob) and "fix" not in blob.lower() and "should" not in blob.lower():
        return ClarifyResult(needs_clarification=True, reason="missing_acceptance_criteria")
    return ClarifyResult(needs_clarification=False)
