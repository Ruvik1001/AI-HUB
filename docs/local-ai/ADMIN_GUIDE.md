# Admin Guide — Local AI

## Fleet / Hub

- Pair devices via Device Gateway; keep `participate_in_server_tasks=false` by default
- Scope projects with `allowed_project_ids`
- Monitor Hub metrics: `record_inference`, `device_connection`, cost analytics

## Workstation policy

- Prefer `privacy_first` / `local_only` for sensitive projects
- Cap `AIHUB_LR_MAX_CONCURRENT`, `AIHUB_LR_MAX_RAM_FRAC`
- Rotate Runtime secret if workstation is reassigned

## Upgrades

1. Stop Runtime
2. Upgrade package / sync workspace
3. `diagnose`
4. Smoke chat with fixture or known model
5. Re-enable IDE Manager

Rollback: reinstall previous wheel; restore data dir from backup if models corrupted.
