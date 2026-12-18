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

## Health (как в коде)

| Endpoint | Смысл |
|----------|--------|
| `GET /livez` | Процесс жив |
| `GET /readyz` | DB обязателен (503 если нет); Redis сообщается |
| `GET /health` | DB + Redis + honesty-поля |

Проверок LiteLLM model-list / Telegram `getMe` в health **нет**.

## Backup / restore (поддерживаемый путь)

```bash
./deploy/scripts/backup.sh <instance> ./backups
CONFIRM=YES ./deploy/scripts/restore.sh ./backups/aihub-….sql.gz
```

Отдельно сохраняйте `secrets.env` / `hub.yaml`.  
`install.sh --restore *.tar.gz` — архив **каталога инстанса**, не SQL из `backup.sh`. Не смешивать.
