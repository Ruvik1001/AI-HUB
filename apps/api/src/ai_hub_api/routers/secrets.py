from __future__ import annotations

from ai_hub_core.models import Role
from fastapi import APIRouter, Depends

from ai_hub_api.deps import AuthContext, require_roles
from ai_hub_api.schemas import (
    SecretCardTest,
)

router = APIRouter(tags=['secrets'])

@router.get("/api/v1/secrets/cards")
async def secrets_cards(ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN))) -> list[dict]:
    _ = ctx
    return [
        {
            "id": "openrouter",
            "title": "OpenRouter API key",
            "why": "Single key for many models (recommended).",
            "steps": [
                "Open https://openrouter.ai/keys",
                "Create a key",
                "Paste into Hub secrets",
                "Test connection",
            ],
            "scopes": "default",
            "env_key": "OPENROUTER_API_KEY",
        },
        {
            "id": "github",
            "title": "GitHub PAT",
            "why": "Remote project clone / PR ops.",
            "steps": [
                "GitHub → Settings → Developer settings → Tokens",
                "Fine-grained or classic with repo scope",
                "Paste into Hub",
                "Test: GET /user",
            ],
            "scopes": "repo, read:org (minimum)",
            "env_key": "GITHUB_TOKEN",
        },
        {
            "id": "telegram",
            "title": "Telegram bot token",
            "why": "Continue chats in Telegram.",
            "steps": ["Talk to @BotFather", "/newbot", "Copy token", "Paste + Test getMe"],
            "scopes": "bot",
            "env_key": "TELEGRAM_BOT_TOKEN",
        },
        {
            "id": "ssh",
            "title": "SSH host access",
            "why": "Deploy / Ansible targets.",
            "steps": [
                "Generate or paste pubkey",
                "Install on host authorized_keys",
                "Test: ssh echo ok",
            ],
            "scopes": "shell on allowlisted hosts",
            "env_key": "SSH_PRIVATE_KEY",
        },
    ]


@router.post("/api/v1/secrets/test")
async def secrets_test(
    body: SecretCardTest,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
) -> dict:
    _ = ctx
    # Never echo secret; format check only — does NOT persist or prove live connectivity.
    last4 = body.value[-4:] if len(body.value) >= 4 else "****"
    ok = len(body.value) >= 8
    return {
        "provider": body.provider,
        "ok": ok,
        "last4": last4,
        "persisted": False,
        "live_connect": False,
        "message": (
            "Format check OK — not persisted; not a live provider probe"
            if ok
            else "Value too short for format check"
        ),
    }


