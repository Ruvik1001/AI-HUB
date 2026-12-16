# Deploy

One hub = one directory under `instances/` + one Docker Compose project.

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

## Health

- `GET /health` — API process
- DB + Redis ping
- LiteLLM models list (when configured)
- Telegram `getMe` (when bot enabled)

## Restore

Archive `data/` + `config/` + `secrets.env`, then:

```bash
./deploy/scripts/install.sh --instance myhub --restore /path/to/backup.tar.gz
```
