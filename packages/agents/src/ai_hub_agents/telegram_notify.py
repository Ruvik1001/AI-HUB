"""Push a message to the user's linked Telegram from any Hub channel (VS/Web)."""

from __future__ import annotations

import os
from typing import Any

import httpx

TELEGRAM_SEND_SPEC = {
    "type": "function",
    "function": {
        "name": "telegram_send",
        "description": (
            "Send a text message to the user's linked Telegram chat. "
            "Use when they ask to notify/write them in TG/Telegram "
            "(«напиши в тг», «пришли в телегу», «сообщи в Telegram»). "
            "Does not use passwords from chat; requires a linked telegram account."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Message body to deliver in Telegram (markdown-ish plain text)",
                },
            },
            "required": ["text"],
        },
    },
}


def telegram_send(
    *,
    text: str,
    telegram_user_id: str | None,
    parse_mode: str | None = None,
) -> dict[str, Any]:
    body = (text or "").strip()
    if not body:
        return {"ok": False, "error": "empty_text"}
    if len(body) > 4000:
        body = body[:3990] + "…"
    tg_id = (telegram_user_id or "").strip()
    if not tg_id:
        return {
            "ok": False,
            "error": "telegram_not_linked",
            "hint": "User must /link the Hub bot in Telegram first",
        }
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    if not token:
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN missing on API"}

    payload: dict[str, Any] = {
        "chat_id": tg_id,
        "text": body,
        "disable_web_page_preview": True,
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        with httpx.Client(timeout=20.0) as client:
            r = client.post(url, json=payload)
        data = r.json() if r.content else {}
        if r.status_code >= 400 or not data.get("ok"):
            return {
                "ok": False,
                "error": "telegram_api_error",
                "status": r.status_code,
                "detail": str(data.get("description") or data)[:500],
            }
        mid = (data.get("result") or {}).get("message_id")
        return {"ok": True, "telegram_user_id": tg_id, "message_id": mid, "chars": len(body)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)[:400]}
