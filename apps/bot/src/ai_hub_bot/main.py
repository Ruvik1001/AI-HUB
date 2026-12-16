from __future__ import annotations

import asyncio
import logging
import os

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.filters import BaseFilter, Command, CommandStart
from aiogram.types import BotCommand, Message

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ai_hub_bot")

API_BASE = os.getenv("API_BASE_URL", "http://api:8000")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
INTERNAL_BOT_SECRET = os.getenv("INTERNAL_BOT_SECRET", "dev-bot-secret")
ALLOWED_IDS = {
    x.strip()
    for x in os.getenv("TELEGRAM_ALLOWED_USER_IDS", "").split(",")
    if x.strip()
}

BOT_COMMANDS = [
    BotCommand(command="start", description="Старт и справка"),
    BotCommand(command="help", description="Список команд"),
    BotCommand(command="link", description="Привязать аккаунт: /link КОД"),
    BotCommand(command="balance", description="Баланс RouterAI / QCode"),
    BotCommand(command="status", description="Статус Hub API"),
]

HELP_TEXT = (
    "Команды AI Hub:\n"
    "/start — приветствие\n"
    "/help — этот список\n"
    "/link <код> — привязка к Web (код в сайдбаре Telegram)\n"
    "/balance — остатки провайдеров\n"
    "/status — health API\n\n"
    "После /link просто пишите текстом или голосом — это тот же чат, что в Web."
)

dp = Dispatcher()


class AllowedUsersFilter(BaseFilter):
    async def __call__(self, message: Message) -> bool:
        if not ALLOWED_IDS:
            return True
        uid = str(message.from_user.id) if message.from_user else ""
        ok = uid in ALLOWED_IDS
        if not ok:
            logger.warning("Blocked telegram user %s", uid)
        return ok


async def api_post(path: str, json: dict) -> dict:
    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(
            f"{API_BASE.rstrip('/')}{path}",
            json=json,
            headers={"X-Bot-Secret": INTERNAL_BOT_SECRET},
        )
        resp.raise_for_status()
        return resp.json()


async def api_get(path: str) -> dict:
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(
            f"{API_BASE.rstrip('/')}{path}",
            headers={"X-Bot-Secret": INTERNAL_BOT_SECRET},
        )
        resp.raise_for_status()
        return resp.json()


@dp.message(AllowedUsersFilter(), CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "AI Hub Factory bot.\n"
        "Только allowlist-пользователи.\n\n"
        f"{HELP_TEXT}"
    )


@dp.message(AllowedUsersFilter(), Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT)


@dp.message(AllowedUsersFilter(), Command("link"))
async def cmd_link(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer(
            "Нужен код из Web → панель Telegram → «Получить код привязки».\n"
            "Пример: /link a1b2c3d4"
        )
        return
    code = parts[1].strip()
    try:
        data = await api_post(
            "/api/v1/channels/telegram/link",
            {
                "code": code,
                "telegram_user_id": str(message.from_user.id if message.from_user else ""),
            },
        )
        await message.answer(f"Привязано как {data.get('email', 'user')}. Можно писать.")
    except Exception as exc:
        logger.exception("link failed")
        await message.answer(f"Link failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("balance"))
async def cmd_balance(message: Message) -> None:
    try:
        data = await api_get("/api/v1/providers/balances")
        await message.answer(f"Balances:\n<pre>{data}</pre>", parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"Balance failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("status"))
async def cmd_status(message: Message) -> None:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{API_BASE.rstrip('/')}/health")
            resp.raise_for_status()
            data = resp.json()
        await message.answer(f"API OK: <code>{data}</code>", parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"API недоступен: {exc}")


@dp.message(AllowedUsersFilter(), F.voice)
async def on_voice(message: Message, bot: Bot) -> None:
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
                "audio_b64": content.hex(),
                "duration": message.voice.duration,
            },
        )
        await message.answer(data.get("reply") or "(no reply)")
    except Exception as exc:
        logger.exception("voice failed")
        await message.answer(f"Voice failed: {exc}")


@dp.message(AllowedUsersFilter(), F.text)
async def on_text(message: Message) -> None:
    if not message.from_user or not message.text:
        return
    # Ignore unknown slash-commands so Telegram menu doesn't fall into chat LLM
    if message.text.startswith("/"):
        await message.answer("Неизвестная команда. /help")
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


@dp.message()
async def on_denied(message: Message) -> None:
    if ALLOWED_IDS and message.from_user and str(message.from_user.id) not in ALLOWED_IDS:
        await message.answer("Доступ запрещён. Бот только для избранных.")


async def _run() -> None:
    bot = Bot(token=BOT_TOKEN)
    await bot.set_my_commands(BOT_COMMANDS)
    logger.info("Registered bot commands: %s", [c.command for c in BOT_COMMANDS])
    await dp.start_polling(bot)


def main() -> None:
    if not BOT_TOKEN:
        logger.warning("TELEGRAM_BOT_TOKEN empty — bot idle")
        return
    logger.info("Telegram allowlist: %s", ALLOWED_IDS or "(open)")
    asyncio.run(_run())


if __name__ == "__main__":
    main()
