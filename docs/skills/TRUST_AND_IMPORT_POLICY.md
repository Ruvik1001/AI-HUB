# Skill trust and import policy

## Rules

1. **Imported skills default to quarantined / untrusted.**
2. Static validation before catalog load (injection, credentials, embedded scripts).
3. **No automatic executable code** from skill packages.
4. **No permission escalation** — imported permissions stripped to `prompt` (+ optional read-only allowlist).
5. Provenance (`source_uri` / publisher) and **license** metadata required for import review.
6. Skills **never receive credentials** and **cannot mutate security policy**; they only describe workflow/expected outcome inside already-granted capabilities.
7. Quarantined skill text is not applied as system instructions until human review promotes status.
8. **Size limits:** manifest ≤64KiB, SKILL.md ≤256KiB, package ≤320KiB.
9. **Checksum:** `content_hash` recorded; mismatch fails import validate.
10. **Signature** metadata may be recorded but is **never auto-trusted** as proof to execute package code.
11. **Revocation:** `revoke_skill(id[, version])` / `manifest.revoked` blocks promote and load as disabled.
12. A skill **cannot grant itself access** or override Policy Engine / system policies.

## API

- `ai_hub_skills.trust.validate_import(...)` (+ size/hash/revocation)
- `ai_hub_skills.trust.quarantine_imported_manifest(...)`
- `ai_hub_skills.trust.skills_cannot_receive_credentials()`
- `POST /api/v1/skills/import/validate`
- `POST /api/v1/skills/{id}/lifecycle` (owner/admin; approve needs eval evidence)
