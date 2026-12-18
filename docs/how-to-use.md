# How to connect and use AI Hub

**Hub:** Shared team instance  
**API:** `http://<HUB_HOST>:8100`  
**Telegram:** bot from your `TELEGRAM_BOT_TOKEN` (allowlist)  
**Web:** optional `web` Compose profile on the same host

> Do not store secrets/passwords in chat or git. Rotate anything that leaked into a chat.  
> Host, emails, and Telegram IDs live only in `instances/*/secrets.env` / `hub.yaml` on the server.

## 1. Web / API login

Seed users come from `SEED_*` in `secrets.env`.

```bash
curl -s -X POST http://<HUB_HOST>:8100/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"owner@example.com\",\"password\":\"YOUR_PASSWORD\"}"
```

Then: `Authorization: Bearer <access_token>`. Health: `GET /health`.

## 2. Session modes (Cursor-like)

- **Ask** — Q&A, cheap models  
- **Plan** — plan without applying  
- **Agent** — execute  
- **Debug** — diagnose and fix  
- **Multitask** — longer parallel tasks  

Plus niche agents (`hotfix`, `architect`, …) or **Auto**.

## 3. Telegram

1. Log in to Web/API.  
2. Get a link-code (`/api/v1/channels/telegram/link-code` or Settings).  
3. In the bot: `/link <code>`.  
4. Chat — history is shared with Web/VS Code.

Put Telegram user ids in `hub.yaml` → `telegram_allowed_user_ids` and restart the bot.

Voice: local STT (faster-whisper) / TTS (Piper). `/voice mirror|on|off`.

Useful: `/chats`, `/chat …`, `/memory`, owner `/usage`, `/active`, `/abort`, `/lock`, `/unlock`.

## 4. Operator Mode

For authorized infra ops (owner/admin; structured SSH by default).

1. Web: Settings → Enable Operator Mode (re-enter password), or  
2. `POST /api/v1/operator/enable` with `{ "password": "...", "ttl_minutes": 60 }`.

SSH hosts: allowlist for non-owners; hub **owner** in Operator Mode may target any host (Hub key / secrets — never passwords from chat).

## 5. Budgets

- `GET /api/v1/usage/summary`  
- `GET /api/v1/usage/export?fmt=csv&days=30`  
- `GET /api/v1/providers/balances`

## 6. VS Code

1. Install extension from `apps/vscode-extension` (`.vsix`).  
2. Set `aihub.apiUrl` and **AI Hub: Login**.  
3. Attach workspace — code stays local (privacy-first).  
4. Optional: **AI Hub: Start PC Bridge**. Ask the agent to `telegram_send` when you want a TG notify.

## 7. Server

Typical ports: API **8100**, Web **3100**. Do not break existing reverse-proxy / TLS on the VPS.
