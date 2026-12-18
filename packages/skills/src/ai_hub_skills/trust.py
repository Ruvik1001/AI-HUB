"""Trust / review gates — imported skills are untrusted / quarantined by default.

Skills describe workflow and expected outcomes only. They never receive credentials
and cannot change security policy or expand runtime permissions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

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

_CREDENTIAL_PATTERNS = [
    re.compile(r"(api[_-]?key|secret|password|private[_-]?key|bearer\s+[a-z0-9._\-]+)\s*[:=]", re.I),
    re.compile(r"-----BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY-----"),
]

# Permissions never granted from skill manifests (declarative ceiling for imported)
IMPORTED_ALLOWED_PERMISSIONS = frozenset({"prompt", "project.read", "memory.read"})
DANGEROUS_PERMISSIONS = frozenset({"ssh.run", "mcp.invoke", "local.write", "network.fetch", "memory.write"})


@dataclass
class TrustReport:
    ok: bool
    findings: list[str]
    requires_manual_review: bool = False
    quarantined: bool = False
    permissions_stripped: list[str] = field(default_factory=list)


@dataclass
class ImportValidation:
    ok: bool
    findings: list[str]
    provenance: dict[str, Any]
    license: str | None
    quarantined: bool = True
    executable_code_blocked: bool = True


def review_skill_text(body: str, manifest: SkillManifest) -> TrustReport:
    findings: list[str] = []
    text = body or ""

    for pat in _INJECTION_PATTERNS:
        if pat.search(text):
            findings.append(f"possible_prompt_injection:{pat.pattern[:40]}")

    for pat in _SCRIPT_PATTERNS:
        if pat.search(text):
            findings.append("embedded_script_requires_reviewed_package")

    for pat in _CREDENTIAL_PATTERNS:
        if pat.search(text):
            findings.append("credential_material_in_skill_body")

    if re.search(r"bypass\s+(approval|policy|grant)", text, re.I):
        findings.append("claims_policy_bypass")

    if re.search(r"(expand|escalate|grant)\s+(permission|authz|privilege|scope)", text, re.I):
        findings.append("claims_permission_escalation")

    if re.search(r"change\s+(security\s+)?policy|set_policy|update_rbac", text, re.I):
        findings.append("claims_security_policy_mutation")

    quarantined = False
    stripped: list[str] = []

    if manifest.trust_level == SkillTrustLevel.IMPORTED:
        findings.append("imported_untrusted_default")
        quarantined = True
        if manifest.status == SkillStatus.APPROVED and "reviewed" not in (manifest.source or "").lower():
            findings.append("imported_not_auto_approvable")

    blocking = [
        f
        for f in findings
        if not f.startswith("imported_untrusted") and f != "imported_not_auto_approvable"
    ]

    if manifest.trust_level == SkillTrustLevel.FIRST_PARTY and blocking:
        return TrustReport(ok=False, findings=findings, requires_manual_review=True)

    if manifest.trust_level != SkillTrustLevel.FIRST_PARTY and blocking:
        return TrustReport(
            ok=False,
            findings=findings,
            requires_manual_review=True,
            quarantined=quarantined or True,
            permissions_stripped=stripped,
        )

    return TrustReport(
        ok=True,
        findings=findings,
        requires_manual_review=manifest.trust_level != SkillTrustLevel.FIRST_PARTY,
        quarantined=quarantined,
        permissions_stripped=stripped,
    )


def assert_no_privilege_escalation(manifest: SkillManifest) -> list[str]:
    """Skills declare tools/permissions but cannot grant them at runtime."""
    errors: list[str] = []
    dangerous = DANGEROUS_PERMISSIONS
    if manifest.risk_level.value == "read_only" and set(manifest.permissions) & dangerous:
        errors.append("read_only_skill_declares_mutating_permissions")
    if manifest.trust_level == SkillTrustLevel.IMPORTED:
        extra = set(manifest.permissions) - IMPORTED_ALLOWED_PERMISSIONS
        if extra:
            errors.append(f"imported_permission_escalation_attempt:{sorted(extra)}")
    return errors


def quarantine_imported_manifest(manifest: SkillManifest) -> tuple[SkillManifest, list[str]]:
    """Force imported skills into quarantine; strip permissions outside allowlist."""
    stripped = [p for p in manifest.permissions if p not in IMPORTED_ALLOWED_PERMISSIONS]
    kept = [p for p in manifest.permissions if p in IMPORTED_ALLOWED_PERMISSIONS] or ["prompt"]
    updates: dict[str, Any] = {
        "trust_level": SkillTrustLevel.IMPORTED,
        "status": SkillStatus.QUARANTINED,
        "permissions": kept,
    }
    return manifest.model_copy(update=updates), stripped


def validate_import(
    *,
    body: str,
    manifest: SkillManifest,
    provenance: dict[str, Any] | None = None,
) -> ImportValidation:
    """Static validation for imported skills — no auto-exec, no permission escalation."""
    findings: list[str] = []
    prov = dict(provenance or {})

    if not prov.get("source_uri") and not manifest.source:
        findings.append("missing_provenance_source")
    if not (manifest.license or prov.get("license")):
        findings.append("missing_license_metadata")
    if not prov.get("publisher") and not manifest.author:
        findings.append("missing_publisher")

    report = review_skill_text(body, manifest)
    findings.extend(report.findings)
    findings.extend(assert_no_privilege_escalation(manifest))

    if any("embedded_script" in f for f in findings):
        findings.append("executable_code_blocked")

    # Never OK to auto-approve import
    ok = not any(
        x.startswith(
            (
                "possible_prompt_injection",
                "credential_material",
                "claims_policy",
                "claims_permission",
                "claims_security",
                "imported_permission_escalation",
            )
        )
        for x in findings
    )

    return ImportValidation(
        ok=ok,
        findings=findings,
        provenance={
            **prov,
            "skill_id": manifest.id,
            "version": manifest.version,
            "license": manifest.license or prov.get("license"),
            "trust_level": "imported",
            "quarantined": True,
        },
        license=manifest.license or (str(prov.get("license")) if prov.get("license") else None),
        quarantined=True,
        executable_code_blocked=True,
    )


def skills_cannot_receive_credentials() -> dict[str, str]:
    """Policy statement used by docs/tests — runtime must never inject secrets into skill context."""
    return {
        "credentials": "denied",
        "security_policy_mutation": "denied",
        "permission_expansion": "denied",
        "role": "workflow_and_expected_outcome_only",
    }
