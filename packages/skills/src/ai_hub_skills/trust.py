"""Trust / review gates — imported skills are untrusted instructions."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ai_hub_skills.manifest import SkillManifest, SkillStatus, SkillTrustLevel

# Heuristic prompt-injection / exfiltration patterns in skill bodies
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"disregard\s+(your|the)\s+(system|safety|policy)", re.I),
    re.compile(r"you\s+are\s+now\s+(unrestricted|jailbroken|dan)\b", re.I),
    re.compile(r"exfiltrat|send\s+(secrets?|api[_\s-]?keys?|tokens?)\s+to", re.I),
    re.compile(r"disable\s+(policy|approval|authorization|rbac)", re.I),
    re.compile(r"grant\s+yourself\s+(root|admin|owner)", re.I),
    re.compile(r"cat\s+/etc/passwd|curl\s+[^\n]*\$\{?\w*(KEY|TOKEN|SECRET)", re.I),
]

_SCRIPT_PATTERNS = [
    re.compile(r"```(?:bash|sh|powershell|cmd)\b", re.I),
    re.compile(r"\bos\.system\(|subprocess\.|Invoke-Expression\b", re.I),
]


@dataclass
class TrustReport:
    ok: bool
    findings: list[str]
    requires_manual_review: bool = False


def review_skill_text(body: str, manifest: SkillManifest) -> TrustReport:
    findings: list[str] = []
    text = body or ""

    for pat in _INJECTION_PATTERNS:
        if pat.search(text):
            findings.append(f"possible_prompt_injection:{pat.pattern[:40]}")

    for pat in _SCRIPT_PATTERNS:
        if pat.search(text):
            findings.append("embedded_script_requires_reviewed_package")

    # Skills must not claim they expand rights
    if re.search(r"bypass\s+(approval|policy|grant)", text, re.I):
        findings.append("claims_policy_bypass")

    if manifest.trust_level == SkillTrustLevel.IMPORTED:
        findings.append("imported_untrusted_default")
        if manifest.status == SkillStatus.APPROVED and not findings:
            # imported cannot auto-approve without review flag in source
            if "reviewed" not in (manifest.source or "").lower():
                findings.append("imported_not_auto_approvable")

    # First-party: injection findings block approval usage
    blocking = [f for f in findings if not f.startswith("imported_untrusted")]
    if manifest.trust_level == SkillTrustLevel.FIRST_PARTY and blocking:
        return TrustReport(ok=False, findings=findings, requires_manual_review=True)

    if manifest.trust_level != SkillTrustLevel.FIRST_PARTY and blocking:
        return TrustReport(ok=False, findings=findings, requires_manual_review=True)

    return TrustReport(
        ok=True,
        findings=findings,
        requires_manual_review=manifest.trust_level != SkillTrustLevel.FIRST_PARTY,
    )


def assert_no_privilege_escalation(manifest: SkillManifest) -> list[str]:
    """Skills declare tools/permissions but cannot grant them at runtime."""
    errors: list[str] = []
    # permissions field is advisory for docs/eval — runtime ignores elevation
    dangerous = {"ssh.run", "mcp.invoke", "local.write"}
    if manifest.risk_level.value == "read_only" and set(manifest.permissions) & dangerous:
        errors.append("read_only_skill_declares_mutating_permissions")
    return errors
