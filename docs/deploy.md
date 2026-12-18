# Deploy

One hub = one directory under `instances/` + one Docker Compose project.

**Canonical ops guide:** [operations/DEPLOYMENT.md](operations/DEPLOYMENT.md) · [UPGRADE_AND_ROLLBACK.md](operations/UPGRADE_AND_ROLLBACK.md) · [MIGRATIONS.md](operations/MIGRATIONS.md).

## Flow

```mermaid
flowchart TD
  A[Copy_instances_template] --> B[Edit_hub.yaml]
  B --> C[Fill_secrets.env_or_wizard]
  C --> D[install.sh]
  D --> E[migrate_healthcheck]
  E --> F[Hub_ready]
  F --> G[update.sh_later]
```

![Deploy flow](assets/deploy-flow.svg)

## Steps

```bash
cp -r instances/_template instances/myhub
cp instances/myhub/secrets.env.example instances/myhub/secrets.env
# edit hub.yaml + secrets.env

./deploy/scripts/install.sh --instance myhub
./deploy/scripts/healthcheck.sh --instance myhub
```

Update:

```bash
./deploy/scripts/update.sh --instance myhub
```

## Ansible

```bash
ansible-playbook deploy/ansible/site.yml -l group_hubs
```

Per-host `hub_id`; secrets via Ansible Vault (not committed).

## Health (as implemented)

| Endpoint | Meaning |
|----------|---------|
| `GET /livez` | Process up (no dependency checks) |
| `GET /readyz` | DB required (503 if down); Redis reported |
| `GET /health` | DB + Redis + honesty fields (`mcp_invoke`, worker, indexer) |

There is **no** LiteLLM model-list or Telegram `getMe` probe in the current health router.

## Backup / restore (supported path)

Database dump (recommended):

```bash
./deploy/scripts/backup.sh <instance> ./backups
# → backups/aihub-<instance>-<stamp>.sql.gz

CONFIRM=YES ./deploy/scripts/restore.sh ./backups/aihub-….sql.gz
```

Also copy `instances/<id>/secrets.env` and hub config offline — they are **not** inside the SQL dump.

`install.sh --restore *.tar.gz` restores an **instance directory archive**, not the `pg_dump` from `backup.sh`. Do not mix the two paths.
