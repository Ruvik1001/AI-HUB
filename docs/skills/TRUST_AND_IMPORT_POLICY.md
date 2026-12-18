# Skill trust and import policy

## Rules

1. **Imported skills default to quarantined / untrusted.**
2. Static validation before catalog load (injection, credentials, embedded scripts).
3. **No automatic executable code** from skill packages.
4. **No permission escalation** — imported permissions stripped to `prompt` (+ optional read-only allowlist).
5. Provenance (`source_uri` / publisher) and **license** metadata required for import review.
6. Skills **never receive credentials** and **cannot mutate security policy**; they only describe workflow/expected outcome inside already-granted capabilities.
7. Quarantined skill text is not applied as system instructions until human review promotes status.

## API

- `ai_hub_skills.trust.validate_import(...)`
- `ai_hub_skills.trust.quarantine_imported_manifest(...)`
- `ai_hub_skills.trust.skills_cannot_receive_credentials()`
