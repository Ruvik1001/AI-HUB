# Postmortem template (blameless)

**Incident id:**  
**Date:**  
**Authors:**  
**Status:** draft | reviewed  

## Summary

What happened, user impact, duration (UTC).

## Timeline

| Time (UTC) | Event | Evidence / trace_id |
| --- | --- | --- |

## Impact

- Affected tenants/projects (ids only, no PII)
- Failed SLOs / error budget burn
- Related deploys (`deployment_version`)

## Root causes

Systemic factors — no blame. Prefer contributing conditions over “human error”.

## What went well

## What went poorly

## Action items

| Action | Owner | Due | Tracking |
| --- | --- | --- | --- |

## Detection & response gaps

Would alerts/runbooks have caught this earlier?

## Review workflow

1. Draft within 3 business days of mitigation.
2. Blameless review with eng + ops (no performance review linkage).
3. File action items; link from incident `final_resolution`.
4. Store under `docs/operations/postmortems/YYYY-MM-DD-<slug>.md`.
