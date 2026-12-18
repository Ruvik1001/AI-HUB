# Disaster recovery plan

## Scope

Recovery of a single self-hosted hub (Postgres + compose services + offline secrets). Multi-region active/active is **out of scope**.

## Severity classes

| Class | Example | Action |
|-------|---------|--------|
| S1 | Disk loss / DB corruption | Restore latest verified dump + secrets; roll images by digest |
| S2 | Bad migrate / app bug | Container rollback to prior digests if schema expand-compatible; else restore dump |
| S3 | Accidental delete of hub data | Point-in-time only if continuous backup exists (not default) |

## Order of recovery

1. Retrieve offline `secrets.env`, `hub.yaml`, `AIHUB_BACKUP_KEY`.
2. Stand up Postgres (empty) with same major version.
3. Restore dump (`restore.sh` / drill).
4. Ensure `aihub_app` role + password (`ensure_app_db_role.sh`).
5. Run migrate **only if** dump is behind head (prefer dump that matches release).
6. Start API/worker/web on **known digests**.
7. Verify `/livez`, `/readyz`, login, one chat, one job.
8. Re-attach object storage / hub-files volume from snapshot.
9. Rotate credentials that may have been exposed during the incident.

## Communication

Use [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md) / ops incident workflow. Do not auto-remediate destructive restores.
