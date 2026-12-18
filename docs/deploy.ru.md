# Деплой

Один хаб = один каталог `instances/` + один проект Docker Compose.

## Поток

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

## Шаги

```bash
cp -r instances/_template instances/myhub
cp instances/myhub/secrets.env.example instances/myhub/secrets.env
# отредактируйте hub.yaml + secrets.env

./deploy/scripts/install.sh --instance myhub
./deploy/scripts/healthcheck.sh --instance myhub
```

Обновление:

```bash
./deploy/scripts/update.sh --instance myhub
```

Прод-стек: `deploy/docker/docker-compose.prod.yml` (API, bot, Postgres, Redis; web — profile `web`).

## Ansible

```bash
ansible-playbook deploy/ansible/site.yml -l group_hubs
```

На хосте свой `hub_id`; секреты через Ansible Vault (не в git).

## Health

- `GET /health` — процесс API + проверки DB/Redis
- список моделей LiteLLM (если настроено)
- Telegram `getMe` (если бот включён)

## Restore

Архив `data/` + `config/` + `secrets.env`, затем:

```bash
./deploy/scripts/install.sh --instance myhub --restore /path/to/backup.tar.gz
```
