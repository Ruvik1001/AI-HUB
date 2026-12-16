from __future__ import annotations

import logging
import os

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ai_hub_bot")

API_BASE = os.getenv("API_BASE_URL", "http://api:8000")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
INTERNAL_BOT_SECRET = os.getenv("INTERNAL_BOT_SECRET", "dev-bot-secret")

dp = Dispatcher()


async def api_post(path: str, json: dict) -> dict:
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"{API_BASE.rstrip('/')}{path}",
            json=json,
            headers={"X-Bot-Secret": INTERNAL_BOT_SECRET},
        )
        resp.raise_for_status()
        return resp.json()


@dp.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "AI Hub Factory bot.\n"
        "Link your account in Web → Settings → Telegram, then chat here to continue the same conversation.\n"
        "Send /link <code> to attach."
    )


@dp.message(Command("link"))
async def cmd_link(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Usage: /link <code>")
        return
    code = parts[1].strip()
    try:
        data = await api_post(
            "/api/v1/channels/telegram/link",
            {"code": code, "telegram_user_id": str(message.from_user.id if message.from_user else "")},
        )
        await message.answer(f"Linked as {data.get('email', 'user')}.")
    except Exception as exc:
        logger.exception("link failed")
        await message.answer(f"Link failed: {exc}")


@dp.message(F.voice)
async def on_voice(message: Message, bot: Bot) -> None:
    """Voice → STT via API adapter → same conversation history."""
    if not message.voice or not message.from_user:
        return
    file = await bot.get_file(message.voice.file_id)
    assert file.file_path
    file_bytes = await bot.download_file(file.file_path)
    content = file_bytes.read() if file_bytes else b""
    try:
        data = await api_post(
            "/api/v1/channels/telegram/voice",
            {
                "telegram_user_id": str(message.from_user.id),
                "audio_b64": content.hex(),  # hex transport for stub STT
                "duration": message.voice.duration,
            },
        )
        await message.answer(data.get("reply") or "(no reply)")
    except Exception as exc:
        logger.exception("voice failed")
        await message.answer(f"Voice failed: {exc}")


@dp.message(F.text)
async def on_text(message: Message) -> None:
    if not message.from_user or not message.text:
        return
    try:
        data = await api_post(
            "/api/v1/channels/telegram/message",
            {"telegram_user_id": str(message.from_user.id), "text": message.text},
        )
        await message.answer(data.get("reply") or "(no reply)")
    except Exception as exc:
        logger.exception("message failed")
        await message.answer(f"Error: {exc}")


def main() -> None:
    if not BOT_TOKEN:
        logger.warning("TELEGRAM_BOT_TOKEN empty — bot idle")
        return
    bot = Bot(token=BOT_TOKEN)
    import asyncio

    asyncio.run(dp.start_polling(bot))


if __name__ == "__main__":
    main()
