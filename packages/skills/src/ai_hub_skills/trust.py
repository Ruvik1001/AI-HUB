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

# Supply-chain limits (bytes) — reject oversized packages before parse expands
MAX_MANIFEST_BYTES = 64_000
MAX_SKILL_MD_BYTES = 256_000
MAX_PACKAGE_BYTES = 320_000

# In-memory revocation set (id@version or id) — operators can extend via env later
_REVOKED: set[str] = set()


def revoke_skill(skill_id: str, version: str | None = None) -> None:
    key = f"{skill_id}@{version}" if version else skill_id
    _REVOKED.add(key)


def is_revoked(skill_id: str, version: str | None = None) -> bool:
    if skill_id in _REVOKED:
        return True
    if version and f"{skill_id}@{version}" in _REVOKED:
        return True
    return False


def clear_revocations_for_tests() -> None:
    _REVOKED.clear()


def check_package_size(*, manifest_yaml: str, skill_md: str) -> list[str]:
    errs: list[str] = []
    mb = len((manifest_yaml or "").encode("utf-8"))
    sb = len((skill_md or "").encode("utf-8"))
    if mb > MAX_MANIFEST_BYTES:
        errs.append(f"manifest_too_large:{mb}>{MAX_MANIFEST_BYTES}")
    if sb > MAX_SKILL_MD_BYTES:
        errs.append(f"skill_md_too_large:{sb}>{MAX_SKILL_MD_BYTES}")
    if mb + sb > MAX_PACKAGE_BYTES:
        errs.append(f"package_too_large:{mb + sb}>{MAX_PACKAGE_BYTES}")
    return errs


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
    manifest_yaml: str | None = None,
    expected_content_hash: str | None = None,
) -> ImportValidation:
    """Static validation for imported skills — no auto-exec, no permission escalation."""
    from ai_hub_skills.manifest import compute_content_hash

    findings: list[str] = []
    prov = dict(provenance or {})

    findings.extend(
        check_package_size(manifest_yaml=manifest_yaml or "", skill_md=body or "")
    )

    if not prov.get("source_uri") and not (manifest.source_uri or manifest.source):
        findings.append("missing_provenance_source")
    if not (manifest.license or prov.get("license")):
        findings.append("missing_license_metadata")
    if not prov.get("publisher") and not manifest.author:
        findings.append("missing_publisher")

    if is_revoked(manifest.id, manifest.version) or manifest.revoked:
        findings.append("revoked_skill")

    if expected_content_hash:
        got = compute_content_hash(manifest_yaml or "", body or "")
        if got != expected_content_hash and expected_content_hash != manifest.content_hash:
            findings.append(f"content_hash_mismatch:got={got}")

    # Signature metadata is recorded but never auto-trusts execution of package code
    if manifest.signature:
        prov["signature_present"] = True
        findings.append("signature_metadata_recorded_not_auto_trusted")

    report = review_skill_text(body, manifest)
    findings.extend(report.findings)
    findings.extend(assert_no_privilege_escalation(manifest))

    if any("embedded_script" in f for f in findings):
        findings.append("executable_code_blocked")

    # Never OK to auto-approve import; size/hash failures are blocking
    blocking_prefixes = (
        "possible_prompt_injection",
        "credential_material",
        "claims_policy",
        "claims_permission",
        "claims_security",
        "imported_permission_escalation",
        "manifest_too_large",
        "skill_md_too_large",
        "package_too_large",
        "content_hash_mismatch",
        "revoked_skill",
        "missing_license",
        "missing_provenance",
    )
    ok = not any(x.startswith(blocking_prefixes) for x in findings)

    return ImportValidation(
        ok=ok,
        findings=findings,
        provenance={
            **prov,
            "skill_id": manifest.id,
            "version": manifest.version,
            "license": manifest.license or prov.get("license"),
            "source_uri": manifest.source_uri or prov.get("source_uri"),
            "content_hash": manifest.content_hash,
            "trust_level": "imported",
            "quarantined": True,
            "executable_code_from_package": "never",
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
