# Secrets setup

**English** | [Русский](SECRETS_SETUP.ru.md)

Templates: `instances/_template/secrets.env.example`, `deploy/.env.example`. Real files stay gitignored.

## Required keys

- `POSTGRES_PASSWORD`
- `JWT_SECRET`
- `AIHUB_MCP_GATEWAY_TOKEN`
- `INTERNAL_BOT_SECRET` if the bot profile is enabled
- Provider keys only if live LLM is required (`LLM_MOCK=0`)

## Generation

```bash
python deploy/scripts/generate_secrets.py --instance myhub --dry-run
python deploy/scripts/generate_secrets.py --instance myhub
```

The script writes `instances/myhub/secrets.env` and does not print values.

## Operator rules

- Enter secrets through an SSH session, OS credential store, or secret manager. Do not paste them into chat.
- Keep a least-privilege deploy account.
- Rotate by writing new values on the server, restarting services, then revoking old provider keys.
- Backup encryption key (`AIHUB_BACKUP_KEY`) stays in offline escrow, never beside dumps.
- Diagnostic bundles redact Authorization headers and secret-like assignments.
