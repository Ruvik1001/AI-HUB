from __future__ import annotations

import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatAction
from aiogram.filters import BaseFilter, Command, CommandStart
from aiogram.types import (
    BotCommand,
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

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
    BotCommand(command="mode", description="Режим: /mode ask|plan|agent|debug|multitask"),
    BotCommand(command="model", description="Модель: /model auto|nano|cheap|standard|strong"),
    BotCommand(command="think", description="Размышления: /think auto|minimal|low|medium|high"),
    BotCommand(command="voice", description="Голос: /voice off|on|mirror"),
    BotCommand(command="chats", description="Список предметных чатов"),
    BotCommand(command="chat", description="Чат: /chat | new Название | имя|id"),
    BotCommand(command="new", description="Алиас: /chat new …"),
    BotCommand(command="memory", description="Знания: /memory | /memory add … | /memory delete …"),
    BotCommand(command="remember", description="Запомнить факт: /remember …"),
    BotCommand(command="operator", description="Опасный режим: /operator on ПАРОЛЬ | off"),
    BotCommand(command="usage", description="Owner: сводка + CSV usage"),
    BotCommand(command="active", description="Owner: активные запросы"),
    BotCommand(command="abort", description="Owner: /abort ID|all"),
    BotCommand(command="lock", description="Owner: экстренная блокировка Hub"),
    BotCommand(command="unlock", description="Owner: снять блокировку"),
    BotCommand(command="whoami", description="Текущий режим и Operator"),
    BotCommand(command="balance", description="Баланс RouterAI / QCode"),
    BotCommand(command="status", description="Статус Hub API"),
    BotCommand(command="invite", description="Owner/admin: /invite email [password]"),
    BotCommand(command="linkcode", description="Owner/admin: /linkcode email — код /link для пользователя"),
    BotCommand(command="token", description="Owner/admin: /token email — access+refresh JWT"),
    BotCommand(command="send", description="Прислать текст на VS Code: /send …"),
    BotCommand(command="rename", description="Переименовать чат: /rename Новое имя"),
    BotCommand(command="context", description="Контекст чата: заполненность + uncompressed"),
    BotCommand(command="users", description="Owner/admin: список пользователей"),
    BotCommand(command="user", description="Owner/admin: block|unblock|password|delete email"),
]

HELP_TEXT = (
    "Команды AI Hub:\n"
    "/start — приветствие\n"
    "/help — этот список\n"
    "/link <код> — привязка к Web\n"
    "/mode <ask|plan|agent|debug|multitask> — режим сессии\n"
    "/model auto|nano|cheap|standard|strong — выбор модели (auto = по режиму/think)\n"
    "/think auto|minimal|low|medium|high — глубина размышлений\n"
    "/voice <off|on|mirror> — ответы голосом\n"
    "Или в сообщении: «ответь голосом» / «ответь текстом»\n"
    "/chats — список предметных чатов\n"
    "/chat — текущий чат\n"
    "/chat new Расклад таро — создать и переключиться\n"
    "/chat jenkins — переключить по имени или id\n"
    "/chat delete [имя|id] — удалить чат (+ его summary)\n"
    "/new [название] — то же, что /chat new\n"
    "/memory [запрос] — summary текущего чата + знания\n"
    "/memory add <факт> — сразу записать в знания\n"
    "/remember <факт> — то же, что /memory add\n"
    "/memory delete <key|запрос> — удалить знание\n"
    "В чате: «запомни, что …» — тоже пишет в знания\n"
    "/operator on <пароль_Hub> — опасный режим (TTL 60м; сообщение с паролем удаляется)\n"
    "/operator off — выключить\n"
    "/whoami — кто я / режим / operator / voice / lock\n"
    "/balance — остатки провайдеров\n"
    "/status — health API\n"
    "/send текст — отправить на онлайн VS Code / ПК\n"
    "/rename Новое имя — переименовать активный чат (общее с Web/VS Code)\n"
    "/invite email [password] — owner/admin: создать пользователя (+ link-код)\n"
    "/linkcode [email] — код /link для себя или пользователя\n"
    "/token email — выдать access+refresh токены пользователю\n"
    "/context — заполненность контекста + uncompressed + summary\n"
    "/users — список аккаунтов\n"
    "/user block|unblock|password|delete email … — управление аккаунтами\n\n"
    "Owner (управление):\n"
    "/usage [дней] — сводка spend + CSV-файл\n"
    "/active — активные запросы сейчас\n"
    "/abort <id|all> — прервать запрос\n"
    "/lock [причина] — стоп для всех + abort активных\n"
    "/unlock — снять блок (с аккаунта, который залочил)\n"
    "/unlock force — снять блок любым owner\n\n"
    "Сложные задачи: /mode agent или Operator. "
    "SSH/docker — после /operator on. "
    "Опасные команды — кнопки Одобрить/Отклонить."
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


def _tg_id(message: Message) -> str:
    return str(message.from_user.id if message.from_user else "")


_PULSE_STAGES_TEXT = (
    "Принял запрос",
    "Собираю контекст",
    "Думаю",
    "Пишу ответ",
    "Ещё работаю — всё живо",
    "Долгий запрос, Hub на связи",
)
_PULSE_STAGES_VOICE = (
    "Слушаю голос",
    "Распознаю речь",
    "Собираю контекст",
    "Думаю",
    "Готовлю ответ",
    "Долгий запрос — всё живо",
)


def _pulse_bar(elapsed: float, width: int = 14) -> str:
    """Indeterminate bouncing block — Telegram has no real % from the API."""
    travel = max(width - 1, 1)
    pos = int(elapsed * 2.2) % (travel * 2)
    if pos >= travel:
        pos = travel * 2 - pos
    cells = ["░"] * width
    cells[min(pos, width - 1)] = "█"
    if pos + 1 < width:
        cells[pos + 1] = "▓"
    return "".join(cells)


def _pulse_text(elapsed: float, *, kind: str = "text") -> str:
    stages = _PULSE_STAGES_VOICE if kind == "voice" else _PULSE_STAGES_TEXT
    stage = stages[min(int(elapsed // 7), len(stages) - 1)]
    secs = int(elapsed)
    clock = f"{secs // 60}:{secs % 60:02d}" if secs >= 60 else f"{secs}с"
    icon = "🎧" if kind == "voice" else "⏳"
    return (
        f"{icon} <b>{stage}</b>\n"
        f"<code>[{_pulse_bar(elapsed)}]</code>  {clock}\n"
        f"<i>не зависло — жду модель</i>"
    )


@asynccontextmanager
async def thinking_pulse(message: Message, *, kind: str = "text"):
    """Live status message + typing action while the API call runs."""
    bot = message.bot
    status = await message.answer(_pulse_text(0, kind=kind), parse_mode="HTML")
    stop = asyncio.Event()
    started = time.monotonic()

    async def _tick() -> None:
        while not stop.is_set():
            elapsed = time.monotonic() - started
            try:
                await bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.TYPING)
            except Exception:  # noqa: BLE001
                pass
            try:
                await status.edit_text(_pulse_text(elapsed, kind=kind), parse_mode="HTML")
            except Exception:  # noqa: BLE001
                pass
            try:
                await asyncio.wait_for(stop.wait(), timeout=2.4)
                break
            except asyncio.TimeoutError:
                continue

    task = asyncio.create_task(_tick())
    try:
        yield status
    finally:
        stop.set()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        try:
            await status.delete()
        except Exception:  # noqa: BLE001
            try:
                await status.edit_text("✅ готово")
            except Exception:  # noqa: BLE001
                pass


async def api_post(path: str, json: dict, *, timeout: float = 180.0) -> dict:
    async with httpx.AsyncClient(timeout=timeout) as client:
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


async def control(message: Message, action: str, **extra) -> dict:
    payload = {"action": action, "telegram_user_id": _tg_id(message), **extra}
    return await api_post("/api/v1/channels/telegram/control", payload)


def _approval_keyboard(approvals: list) -> InlineKeyboardMarkup | None:
    rows: list[list[InlineKeyboardButton]] = []
    for item in approvals[:5]:
        aid = str(item.get("approval_id") or "")
        if not aid:
            continue
        host = str(item.get("host") or "?")[:20]
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"✅ Одобрить ({host})",
                    callback_data=f"appr:{aid}",
                ),
                InlineKeyboardButton(
                    text="❌ Отклонить",
                    callback_data=f"rej:{aid}",
                ),
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


def _mode_suggest_keyboard(data: dict) -> InlineKeyboardMarkup | None:
    mode = str(data.get("suggested_mode") or "").strip().lower()
    if mode not in {"ask", "plan", "agent", "debug", "multitask"}:
        return None
    reason = str(data.get("suggested_mode_reason") or "")[:40]
    label = f"→ Mode {mode}" + (f" · {reason}" if reason else "")
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=label[:64], callback_data=f"mode:{mode}")]
        ]
    )


async def _send_reply(message: Message, data: dict, *, show_transcript: str | None = None) -> None:
    if show_transcript:
        await message.answer(f"🗣 <i>{show_transcript}</i>", parse_mode="HTML")

    reasoning = str(data.get("reasoning") or "").strip()
    if reasoning:
        short = reasoning if len(reasoning) < 1500 else reasoning[:1490] + "…"
        await message.answer(f"💭 <b>Рассуждение</b>\n{short}", parse_mode="HTML")

    trace = data.get("tool_trace") or []
    if isinstance(trace, list) and trace:
        lines = ["⚙️ <b>Вызовы</b>"]
        for step in trace[:12]:
            if not isinstance(step, dict):
                continue
            mark = "✅" if step.get("ok", True) else "❌"
            tool = step.get("tool") or "?"
            args = str(step.get("args") or "")[:120]
            lines.append(f"{mark} <code>{tool}</code> {args}".rstrip())
        await message.answer("\n".join(lines), parse_mode="HTML")

    prefix = ""
    if data.get("operator"):
        prefix = "🛠 Operator · "
    elif data.get("mode"):
        prefix = f"[{data.get('mode')}] "
    reply = data.get("reply") or "(no reply)"
    footer = data.get("usage_footer") or ""
    body = f"{prefix}{reply}" if len(prefix + reply) < 3500 else reply
    text = f"{body}\n\n{footer}" if footer else body
    if len(text) > 4000:
        text = text[:3990] + "…"
    kb = _approval_keyboard(list(data.get("pending_approvals") or []))
    if kb is None:
        kb = _mode_suggest_keyboard(data)

    writes = [
        s
        for s in (data.get("tool_trace") or [])
        if isinstance(s, dict) and s.get("tool") in {"local_write", "local_apply_patch"}
    ]
    if writes:
        paths = []
        for s in writes[:8]:
            args = str(s.get("args") or "")[:80]
            paths.append(f"• {s.get('tool')} {args}")
        await message.answer(
            "📝 Правки на PC (diff/rollback — в VS Code):\n" + "\n".join(paths),
            parse_mode="HTML",
        )

    if data.get("voice") and data.get("audio_hex") and not kb:
        try:
            audio = bytes.fromhex(str(data["audio_hex"]))
            voice_file = BufferedInputFile(audio, filename="reply.ogg")
            caption = body if len(body) <= 900 else body[:897] + "…"
            await message.answer_voice(voice_file, caption=caption)
            await message.answer(text if len(body) > 900 else (footer or text))
            return
        except Exception:
            logger.exception("voice send failed; falling back to text")
            err = data.get("voice_error")
            if err:
                await message.answer(f"(TTS error: {err})")

    elif data.get("voice_error"):
        await message.answer(f"(TTS недоступен: {data.get('voice_error')})")

    await message.answer(text, reply_markup=kb)
    for att in data.get("attachments") or []:
        hx = att.get("hex") or ""
        if not hx or att.get("too_large"):
            await message.answer(
                f"📎 Файл {att.get('filename')} сохранён (file_id={att.get('file_id')}), "
                "слишком большой для TG — скачай через Hub."
            )
            continue
        try:
            raw = bytes.fromhex(hx)
            doc = BufferedInputFile(raw, filename=str(att.get("filename") or "file.bin"))
            await message.answer_document(doc)
        except Exception:
            logger.exception("attachment send failed")


@dp.message(AllowedUsersFilter(), CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer("AI Hub Factory bot.\n\n" + HELP_TEXT)


@dp.message(AllowedUsersFilter(), Command("help"))
async def cmd_help(message: Message) -> None:
    try:
        await message.answer(HELP_TEXT)
    except Exception as exc:
        logger.exception("help failed")
        # Fallback without formatting / length edge cases
        try:
            await message.answer(HELP_TEXT[:3500])
        except Exception:
            await message.answer(f"help failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("remember"))
async def cmd_remember(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    fact = parts[1].strip() if len(parts) > 1 else ""
    if not fact:
        await message.answer("Пример: /remember предпочитаю краткие ответы на русском")
        return
    try:
        data = await control(message, "memory_add", content=fact)
        items = data.get("knowledge") or []
        keys = ", ".join(f"<code>{i.get('key')}</code>" for i in items[:5]) or "—"
        await message.answer(f"✅ В знания: {keys}\nПроверка: /memory", parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"remember failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("link"))
async def cmd_link(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Нужен код из Web → Telegram → «Получить код».\nПример: /link a1b2c3d4")
        return
    try:
        data = await api_post(
            "/api/v1/channels/telegram/link",
            {"code": parts[1].strip(), "telegram_user_id": _tg_id(message)},
        )
        await message.answer(f"Привязано как {data.get('email', 'user')}.")
    except Exception as exc:
        logger.exception("link failed")
        await message.answer(f"Link failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("mode"))
async def cmd_mode(message: Message) -> None:
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer("Использование: /mode ask|plan|agent|debug|multitask")
        return
    try:
        data = await control(message, "mode", mode=parts[1].lower())
        await message.answer(f"Режим: <b>{data.get('mode')}</b>", parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"Не удалось сменить режим: {exc}")


@dp.message(AllowedUsersFilter(), Command("model"))
async def cmd_model(message: Message) -> None:
    parts = (message.text or "").split()
    if len(parts) < 2:
        try:
            data = await control(message, "whoami")
            await message.answer(
                f"Модель сейчас: <b>{data.get('model_pref', 'auto')}</b>\n"
                "Сменить: /model auto|nano|cheap|standard|strong\n"
                "auto — по режиму и /think",
                parse_mode="HTML",
            )
        except Exception as exc:
            await message.answer(f"model failed: {exc}")
        return
    pref = parts[1].lower()
    try:
        data = await control(message, "model", tier=pref)
        await message.answer(f"Model: <b>{data.get('model_pref')}</b>", parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"model failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("think"))
async def cmd_think(message: Message) -> None:
    parts = (message.text or "").split()
    if len(parts) < 2:
        try:
            data = await control(message, "whoami")
            await message.answer(
                f"Размышления: <b>{data.get('thinking', 'auto')}</b>\n"
                "Сменить: /think auto|minimal|low|medium|high\n"
                "auto — по режиму (ask→low, debug→high, …)",
                parse_mode="HTML",
            )
        except Exception as exc:
            await message.answer(f"think failed: {exc}")
        return
    level = parts[1].lower()
    try:
        data = await control(message, "think", level=level)
        await message.answer(f"Think: <b>{data.get('thinking')}</b>", parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"think failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("chats"))
async def cmd_chats(message: Message) -> None:
    try:
        data = await control(message, "chats")
        chats = data.get("chats") or []
        if not chats:
            await message.answer("Чатов пока нет. Создайте: /chat new Тема")
            return
        lines = ["Предметные чаты (★ = активный):"]
        for c in chats:
            mark = "★" if c.get("active") else "·"
            short = str(c.get("id") or "")[:8]
            lines.append(f"{mark} <b>{c.get('title')}</b> <code>{short}</code>")
        lines.append("\n/chat new Тема · /chat имя_или_id")
        await message.answer("\n".join(lines), parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"chats failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("chat"))
async def cmd_chat(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=2)
    try:
        if len(parts) == 1:
            data = await control(message, "chats")
            active = next((c for c in (data.get("chats") or []) if c.get("active")), None)
            if not active:
                await message.answer("Нет активного чата. /chat new Тема")
                return
            await message.answer(
                f"Активный чат: <b>{active.get('title')}</b>\n"
                f"<code>{active.get('id')}</code>\n"
                "Список: /chats · Удалить: /chat delete",
                parse_mode="HTML",
            )
            return
        sub = parts[1].lower()
        if sub == "new":
            title = parts[2].strip() if len(parts) > 2 else "Новый чат"
            data = await control(message, "newchat", title=title)
            await message.answer(
                f"🆕 Чат <b>{data.get('title')}</b>\n"
                f"<code>{data.get('conversation_id')}</code>\n"
                "Knowledge общие; summary/история — только этого чата.",
                parse_mode="HTML",
            )
            return
        if sub in {"delete", "del", "rm", "remove"}:
            ref = parts[2].strip() if len(parts) > 2 else ""
            data = await control(message, "chat_delete", ref=ref)
            await message.answer(
                f"🗑 Удалён чат <b>{data.get('title')}</b>\n"
                f"<code>{data.get('deleted_id')}</code>"
                + (
                    f"\nАктивный теперь: <code>{str(data.get('active_id') or '')[:8] or '—'}</code>"
                ),
                parse_mode="HTML",
            )
            return
        ref = " ".join(parts[1:]).strip()
        data = await control(message, "chat_switch", ref=ref)
        await message.answer(
            f"Переключено → <b>{data.get('title')}</b>\n<code>{data.get('conversation_id')}</code>",
            parse_mode="HTML",
        )
    except Exception as exc:
        await message.answer(f"chat failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("new"))
async def cmd_new(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    title = parts[1].strip() if len(parts) > 1 else "Новый чат"
    try:
        data = await control(message, "newchat", title=title)
        await message.answer(
            f"🆕 Чат <b>{data.get('title')}</b>\n<code>{data.get('conversation_id')}</code>",
            parse_mode="HTML",
        )
    except Exception as exc:
        await message.answer(f"new chat failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("rename"))
async def cmd_rename(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    title = parts[1].strip() if len(parts) > 1 else ""
    if not title:
        await message.answer("Использование: /rename Новое название чата")
        return
    try:
        data = await control(message, "rename", title=title)
        await message.answer(
            f"✏️ Чат переименован → <b>{data.get('title')}</b>",
            parse_mode="HTML",
        )
    except Exception as exc:
        await message.answer(f"rename failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("send"))
async def cmd_send(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    text = parts[1].strip() if len(parts) > 1 else ""
    if not text:
        await message.answer("Использование: /send текст для VS Code на ПК")
        return
    try:
        data = await control(message, "deliver", text=text, title="AI Hub · Telegram")
        if data.get("ok"):
            await message.answer("✅ Отправлено на онлайн VS Code / bridge")
        else:
            await message.answer(f"Не удалось: {data.get('error') or data}")
    except Exception as exc:
        await message.answer(f"send failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("context"))
async def cmd_context(message: Message) -> None:
    try:
        data = await control(message, "context")
        preview = data.get("uncompressed_preview") or []
        summary = (data.get("summary") or "").strip() or "(пусто)"
        if len(summary) > 1200:
            summary = summary[:1200] + "…"
        bar = "█" * (int(data.get("fill_pct") or 0) // 10) + "░" * (
            10 - int(data.get("fill_pct") or 0) // 10
        )
        lines = [
            f"Контекст: <b>{data.get('title')}</b>",
            f"Заполненность до сжатия: <b>{data.get('fill_pct')}%</b> [{bar}]",
            f"Сообщений (скан): {data.get('message_count')} · hot {data.get('hot_count')}/{data.get('hot_window')}",
            f"Сжатие срабатывает около {data.get('compact_trigger')} реплик"
            + (" · <b>скоро compact</b>" if data.get("will_compact_soon") else ""),
            f"Summary chars: {data.get('summary_chars')}",
            "",
            "<b>Uncompressed (горячее окно):</b>",
        ]
        lines.extend(f"· {x}" for x in preview[-12:])
        if not preview:
            lines.append("· (пусто)")
        lines.extend(["", "<b>Rolling summary:</b>", summary])
        await message.answer("\n".join(lines), parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"context failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("users"))
async def cmd_users(message: Message) -> None:
    try:
        data = await control(message, "users")
        rows = data.get("users") or []
        lines = ["Пользователи Hub:"]
        for u in rows:
            mark = "✅" if u.get("is_active") else "🚫"
            lines.append(
                f"{mark} <code>{u.get('email')}</code> · {u.get('role')} · {u.get('display_name')}"
            )
        lines.append(
            "\n/user block email · /user unblock email\n"
            "/user password email NEWPASS · /user delete email"
        )
        await message.answer("\n".join(lines), parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"users failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("user"))
async def cmd_user(message: Message) -> None:
    parts = (message.text or "").split()
    if len(parts) < 3:
        await message.answer(
            "Использование:\n"
            "/user block email\n"
            "/user unblock email\n"
            "/user password email NEWPASS\n"
            "/user delete email"
        )
        return
    action = parts[1].lower()
    email = parts[2].strip()
    try:
        if action in {"block", "disable"}:
            data = await control(message, "user_set", email=email, is_active=False)
            await message.answer(f"🚫 Заблокирован: <code>{data.get('email')}</code>", parse_mode="HTML")
            return
        if action in {"unblock", "enable"}:
            data = await control(message, "user_set", email=email, is_active=True)
            await message.answer(f"✅ Разблокирован: <code>{data.get('email')}</code>", parse_mode="HTML")
            return
        if action in {"password", "pass", "pwd"}:
            if len(parts) < 4:
                await message.answer("Нужен пароль: /user password email NEWPASS")
                return
            pwd = parts[3]
            data = await control(message, "user_set", email=email, password=pwd)
            await message.answer(f"🔑 Пароль обновлён: <code>{data.get('email')}</code>", parse_mode="HTML")
            try:
                await message.delete()
            except Exception:
                pass
            return
        if action in {"delete", "del", "rm"}:
            data = await control(message, "user_delete", email=email)
            await message.answer(f"🗑 Удалён: <code>{data.get('deleted')}</code>", parse_mode="HTML")
            return
        await message.answer("Неизвестное действие. block|unblock|password|delete")
    except Exception as exc:
        await message.answer(f"user failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("invite"))
async def cmd_invite(message: Message) -> None:
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer(
            "Использование: /invite user@email.com [password]\n"
            "Создаёт аккаунт + Telegram link-код (~15м)."
        )
        return
    email = parts[1].strip()
    password = parts[2].strip() if len(parts) > 2 else ""
    try:
        data = await control(message, "invite", email=email, password=password or None, with_link=True)
        link = data.get("link_code") or "—"
        await message.answer(
            "✅ Пользователь создан\n"
            f"Email: <code>{data.get('email')}</code>\n"
            f"Пароль: <code>{data.get('password')}</code>\n"
            f"Роль: {data.get('role')}\n"
            f"Link: <code>/link {link}</code> (~{data.get('link_expires_hint') or '15m'})\n"
            "Пароль → Web/VS Code Login. Код → бот /link.",
            parse_mode="HTML",
        )
        try:
            await message.delete()
        except Exception:
            pass
    except Exception as exc:
        await message.answer(f"invite failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("linkcode"))
async def cmd_linkcode(message: Message) -> None:
    parts = (message.text or "").split()
    email = parts[1].strip() if len(parts) > 1 else ""
    try:
        data = await control(message, "link_code", email=email or None)
        await message.answer(
            "🔗 Код привязки Telegram\n"
            f"User: <code>{data.get('email')}</code>\n"
            f"Код: <code>{data.get('link_code')}</code> (~{data.get('expires_hint')})\n"
            f"В боте: <code>{data.get('usage')}</code>",
            parse_mode="HTML",
        )
    except Exception as exc:
        await message.answer(f"linkcode failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("token"))
async def cmd_token(message: Message) -> None:
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer("Использование: /token user@email.com")
        return
    email = parts[1].strip()
    try:
        data = await control(message, "issue_tokens", email=email)
        access = str(data.get("access_token") or "")
        refresh = str(data.get("refresh_token") or "")
        await message.answer(
            "🎟 Токены (один раз)\n"
            f"User: <code>{data.get('email')}</code> · {data.get('role')}\n"
            f"access:\n<code>{access}</code>\n"
            f"refresh:\n<code>{refresh}</code>\n"
            "VS Code: Login или Import tokens.",
            parse_mode="HTML",
        )
        try:
            await message.delete()
        except Exception:
            pass
    except Exception as exc:
        await message.answer(f"token failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("memory"))
async def cmd_memory(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=2)
    try:
        if len(parts) >= 2 and parts[1].lower() in {"delete", "del", "rm", "forget"}:
            target = parts[2].strip() if len(parts) > 2 else ""
            if not target:
                await message.answer(
                    "Удалить знание:\n"
                    "/memory delete <key>\n"
                    "/memory delete расклад — по совпадению в key/тексте"
                )
                return
            # Prefer exact key if looks like slug; also try as query match
            data = await control(message, "memory_delete", key=target)
            if not data.get("ok"):
                data = await control(message, "memory_delete", query=target)
            n = int(data.get("deleted") or 0)
            if n:
                await message.answer(f"🗑 Удалено знаний: <b>{n}</b>", parse_mode="HTML")
            else:
                await message.answer(f"Не найдено: <code>{target}</code>", parse_mode="HTML")
            return

        if len(parts) >= 2 and parts[1].lower() in {"add", "save", "set", "note"}:
            fact = parts[2].strip() if len(parts) > 2 else ""
            if not fact:
                await message.answer("Пример: /memory add я работаю в timezone UTC+3")
                return
            data = await control(message, "memory_add", content=fact)
            items = data.get("knowledge") or []
            keys = ", ".join(f"<code>{i.get('key')}</code>" for i in items[:5]) or "—"
            await message.answer(f"✅ Сохранено: {keys}", parse_mode="HTML")
            return

        query = parts[1].strip() if len(parts) > 1 else ""
        data = await control(message, "memory", query=query)
        summary = data.get("summary") or "(пусто)"
        if len(summary) > 1200:
            summary = summary[:1200] + "…"
        lines = [f"<b>Rolling summary</b>\n{summary}", "", "<b>Knowledge</b>"]
        items = data.get("knowledge") or []
        if not items:
            lines.append("(нет записей" + (f" по «{query}»)" if query else ")"))
        for it in items[:12]:
            topics = ", ".join(it.get("topics") or [])
            tag = f" · {topics}" if topics else ""
            lines.append(f"• <code>{it.get('key')}</code>{tag}\n{it.get('content')}")
        lines.append("\nУдалить: /memory delete &lt;key|текст&gt;")
        await message.answer("\n".join(lines), parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"memory failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("voice"))
async def cmd_voice(message: Message) -> None:
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer(
            "Ответы голосом (Piper TTS):\n"
            "/voice off — только текст\n"
            "/voice on — всегда голосом\n"
            "/voice mirror — голосом, если вы прислали ГС (по умолчанию)\n\n"
            "Разово: напишите «ответь голосом» в сообщении."
        )
        return
    mode = parts[1].lower()
    if mode not in {"off", "on", "mirror"}:
        await message.answer("Используйте: /voice off|on|mirror")
        return
    try:
        data = await control(message, "voice", mode=mode)
        labels = {
            "off": "только текст",
            "on": "всегда голосом",
            "mirror": "голосом на ГС",
        }
        await message.answer(
            f"Voice: <b>{data.get('voice_reply')}</b> — {labels.get(mode, mode)}",
            parse_mode="HTML",
        )
    except Exception as exc:
        await message.answer(f"Voice failed: {exc}")


async def _delete_user_message(message: Message) -> bool:
    """Best-effort scrub of a message that may contain secrets (Hub password)."""
    try:
        await message.delete()
        return True
    except Exception as exc:  # noqa: BLE001
        # Private chats often forbid bots deleting the user's messages.
        logger.warning("Failed to delete user message %s: %s", message.message_id, exc)
        return False


@dp.message(AllowedUsersFilter(), Command("operator"))
async def cmd_operator(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 2:
        await message.answer(
            "Опасный режим (SSH/docker tools):\n"
            "/operator on <пароль_от_Hub>\n"
            "/operator off\n\n"
            "Пароль — от входа в Web (не пароль сервера).\n"
            "Сообщение с паролем бот попытается удалить сразу."
        )
        return
    sub = parts[1].lower()
    try:
        if sub in {"on", "enable", "1", "true"}:
            if len(parts) < 3:
                await message.answer("Нужен пароль Hub: /operator on МОЙ_ПАРОЛЬ")
                return
            password = parts[2]
            # Drop the password message ASAP (before Hub round-trip when possible).
            scrubbed = await _delete_user_message(message)
            try:
                data = await control(message, "operator_on", password=password, ttl_minutes=60)
            finally:
                # Avoid lingering references in this frame
                password = ""
                parts = []
            note = (
                "Сообщение с паролем удалено."
                if scrubbed
                else (
                    "⚠️ Не удалось удалить ваше сообщение с паролем "
                    "(часто так в личке Telegram) — удалите его вручную."
                )
            )
            await message.answer(
                f"Operator Mode <b>ON</b> до {data.get('until')}\n"
                f"{note}\n"
                "SSH/docker по allowlist. Без нравственных отказов в ответах. "
                "Не кидайте пароли серверов в чат.",
                parse_mode="HTML",
            )
        elif sub in {"off", "disable", "0", "false"}:
            await control(message, "operator_off")
            await message.answer("Operator Mode <b>OFF</b>", parse_mode="HTML")
        else:
            await message.answer("Используйте: /operator on ПАРОЛЬ  или  /operator off")
    except Exception as exc:
        await message.answer(f"Operator failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("whoami"))
async def cmd_whoami(message: Message) -> None:
    try:
        data = await control(message, "whoami")
        lock = data.get("lockdown") or {}
        lock_line = (
            f"\nLock: <b>ON</b> by {lock.get('by_email') or '?'} — {lock.get('reason') or '—'}"
            if lock.get("locked")
            else "\nLock: <b>OFF</b>"
        )
        await message.answer(
            f"Email: <code>{data.get('email')}</code>\n"
            f"Role: <b>{data.get('role')}</b>\n"
            f"Mode: <b>{data.get('mode')}</b>\n"
            f"Model: <b>{data.get('model_pref', 'auto')}</b>\n"
            f"Think: <b>{data.get('thinking', 'auto')}</b>\n"
            f"Voice: <b>{data.get('voice_reply', 'mirror')}</b>\n"
            f"Chat: <b>{data.get('chat_title') or '—'}</b>"
            + (f" <code>{str(data.get('chat_id') or '')[:8]}</code>" if data.get("chat_id") else "")
            + "\n"
            f"Operator: <b>{'ON' if data.get('operator') else 'OFF'}</b>"
            + (f"\nUntil: {data.get('operator_until')}" if data.get("operator") else "")
            + lock_line
            + f"\nActive req: <b>{data.get('active_count', 0)}</b>",
            parse_mode="HTML",
        )
    except Exception as exc:
        await message.answer(f"whoami failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("usage"))
async def cmd_usage(message: Message) -> None:
    parts = (message.text or "").split()
    days = 30
    if len(parts) >= 2 and parts[1].isdigit():
        days = int(parts[1])
    try:
        data = await control(message, "usage", days=days)
        s = data.get("summary") or {}
        text = (
            f"Usage {days}d · rows={data.get('rows')}\n"
            f"Day ${float(s.get('daily_spend') or 0):.4f} / {s.get('limits', {}).get('daily_usd')}\n"
            f"Month ${float(s.get('monthly_spend') or 0):.4f} / {s.get('limits', {}).get('monthly_usd')}\n"
            f"Hub ${float(s.get('hub_monthly_spend') or 0):.4f} / {s.get('limits', {}).get('hub_monthly_usd')}"
        )
        await message.answer(text)
        csv_body = data.get("csv") or ""
        if csv_body:
            doc = BufferedInputFile(
                csv_body.encode("utf-8"),
                filename=str(data.get("filename") or "usage.csv"),
            )
            await message.answer_document(doc, caption=f"usage export · {days}d")
    except Exception as exc:
        await message.answer(f"usage failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("active"))
async def cmd_active(message: Message) -> None:
    try:
        data = await control(message, "active")
        items = data.get("active") or []
        if not items:
            await message.answer("Активных запросов нет.")
            return
        lines = [f"Активные ({len(items)}):"]
        for it in items:
            lines.append(
                f"• <code>{it.get('id')}</code> · {it.get('email')} · "
                f"{it.get('kind')}/{it.get('channel')} · {it.get('age_sec')}s\n"
                f"  {(it.get('preview') or '')[:80]}"
            )
        lines.append("\nПрервать: /abort &lt;id&gt; или /abort all")
        await message.answer("\n".join(lines), parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"active failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("abort"))
async def cmd_abort(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Использование: /abort &lt;id&gt; или /abort all", parse_mode="HTML")
        return
    target = parts[1].strip()
    try:
        data = await control(message, "abort", request_id=target)
        if target.lower() in {"all", "*"}:
            await message.answer(f"⏹ Abort all: {data.get('count', 0)}")
        elif data.get("ok"):
            await message.answer(f"⏹ Aborted <code>{target}</code>", parse_mode="HTML")
        else:
            await message.answer(f"Не найдено: {target}")
    except Exception as exc:
        await message.answer(f"abort failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("lock"))
async def cmd_lock(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    reason = parts[1].strip() if len(parts) > 1 else "emergency lockdown"
    try:
        data = await control(message, "lock", reason=reason)
        lock = data.get("lockdown") or {}
        aborted = data.get("aborted") or {}
        await message.answer(
            f"🔒 Hub <b>LOCKED</b>\n"
            f"By: {lock.get('by_email')}\n"
            f"Reason: {lock.get('reason')}\n"
            f"Aborted active: {aborted.get('count', 0)}\n\n"
            f"Снять: /unlock (с этого аккаунта)",
            parse_mode="HTML",
        )
    except Exception as exc:
        await message.answer(f"lock failed: {exc}")


@dp.message(AllowedUsersFilter(), Command("unlock"))
async def cmd_unlock(message: Message) -> None:
    parts = (message.text or "").split()
    force = len(parts) > 1 and parts[1].lower() in {"force", "--force", "1"}
    try:
        data = await control(message, "unlock", force=force)
        await message.answer("🔓 Hub <b>UNLOCKED</b> — можно работать.", parse_mode="HTML")
        _ = data
    except Exception as exc:
        await message.answer(f"unlock failed: {exc}")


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


@dp.callback_query(F.data.startswith("mode:"))
async def on_mode_suggest_callback(query: CallbackQuery) -> None:
    mode = (query.data or "").split(":", 1)[-1].strip().lower()
    if mode not in {"ask", "plan", "agent", "debug", "multitask"}:
        await query.answer("bad mode", show_alert=True)
        return
    try:
        # reuse control helper — needs a Message-like object
        if not query.message:
            await query.answer("no message")
            return
        data = await control(query.message, "mode", mode=mode)
        await query.answer(f"Mode → {data.get('mode')}")
        await query.message.answer(f"Режим: <b>{data.get('mode')}</b>", parse_mode="HTML")
    except Exception as exc:
        await query.answer(str(exc)[:180], show_alert=True)


@dp.callback_query(F.data.startswith("appr:") | F.data.startswith("rej:"))
async def on_approval_callback(query: CallbackQuery) -> None:
    if not query.from_user or not query.data:
        await query.answer()
        return
    uid = str(query.from_user.id)
    if ALLOWED_IDS and uid not in ALLOWED_IDS:
        await query.answer("Нет доступа", show_alert=True)
        return
    decision = "approve" if query.data.startswith("appr:") else "reject"
    approval_id = query.data.split(":", 1)[1]
    await query.answer("Ок…" if decision == "approve" else "Отклоняю…")
    try:
        data = await api_post(
            "/api/v1/channels/telegram/approve",
            {
                "telegram_user_id": uid,
                "approval_id": approval_id,
                "decision": decision,
            },
            timeout=120.0,
        )
        text = data.get("message") or ("Готово." if data.get("ok") else "Не вышло.")
        if query.message:
            try:
                await query.message.edit_reply_markup(reply_markup=None)
            except Exception:  # noqa: BLE001
                pass
            await query.message.answer(text)
        else:
            bot = query.bot
            await bot.send_message(query.from_user.id, text)
    except Exception as exc:
        logger.exception("approval failed")
        if query.message:
            await query.message.answer(f"Approval failed: {exc}")


@dp.message(AllowedUsersFilter(), F.photo)
async def on_photo(message: Message, bot: Bot) -> None:
    if not message.photo or not message.from_user:
        return
    photo = message.photo[-1]
    file = await bot.get_file(photo.file_id)
    assert file.file_path
    file_bytes = await bot.download_file(file.file_path)
    content = file_bytes.read() if file_bytes else b""
    try:
        async with thinking_pulse(message, kind="text"):
            data = await api_post(
                "/api/v1/channels/telegram/photo",
                {
                    "telegram_user_id": _tg_id(message),
                    "image_hex": content.hex(),
                    "mime": "image/jpeg",
                    "caption": message.caption or "",
                    "filename": "photo.jpg",
                },
                timeout=300.0,
            )
        await _send_reply(message, data)
    except Exception as exc:
        logger.exception("photo failed")
        await message.answer(f"Photo failed: {exc}")


@dp.message(AllowedUsersFilter(), F.document)
async def on_document(message: Message, bot: Bot) -> None:
    if not message.document or not message.from_user:
        return
    doc = message.document
    if (doc.file_size or 0) > 12_000_000:
        await message.answer("Файл больше 12MB — пока не принимаю.")
        return
    file = await bot.get_file(doc.file_id)
    assert file.file_path
    file_bytes = await bot.download_file(file.file_path)
    content = file_bytes.read() if file_bytes else b""
    try:
        async with thinking_pulse(message, kind="text"):
            data = await api_post(
                "/api/v1/channels/telegram/document",
                {
                    "telegram_user_id": _tg_id(message),
                    "file_hex": content.hex(),
                    "filename": doc.file_name or "upload.bin",
                    "mime": doc.mime_type or "application/octet-stream",
                    "caption": message.caption or "",
                },
                timeout=300.0,
            )
        await _send_reply(message, data)
    except Exception as exc:
        logger.exception("document failed")
        await message.answer(f"Document failed: {exc}")


@dp.message(AllowedUsersFilter(), F.voice)
async def on_voice(message: Message, bot: Bot) -> None:
    if not message.voice or not message.from_user:
        return
    file = await bot.get_file(message.voice.file_id)
    assert file.file_path
    file_bytes = await bot.download_file(file.file_path)
    content = file_bytes.read() if file_bytes else b""
    try:
        async with thinking_pulse(message, kind="voice"):
            data = await api_post(
                "/api/v1/channels/telegram/voice",
                {
                    "telegram_user_id": _tg_id(message),
                    "audio_hex": content.hex(),
                    "audio_b64": content.hex(),  # legacy field name (hex payload)
                    "duration": message.voice.duration,
                },
                timeout=300.0,
            )
        await _send_reply(message, data, show_transcript=data.get("transcript"))
    except httpx.HTTPStatusError as exc:
        detail = ""
        try:
            detail = exc.response.json().get("detail") or ""
        except Exception:  # noqa: BLE001
            detail = exc.response.text[:300]
        if exc.response.status_code == 423:
            await message.answer(f"🔒 Hub заблокирован.\n{detail}\nOwner: /unlock")
        elif exc.response.status_code == 499:
            await message.answer("⏹ Запрос прерван (/abort).")
        else:
            await message.answer(f"Voice failed {exc.response.status_code}: {detail or exc}")
    except Exception as exc:
        logger.exception("voice failed")
        await message.answer(f"Voice failed: {exc}")


@dp.message(AllowedUsersFilter(), F.text)
async def on_text(message: Message) -> None:
    if not message.from_user or not message.text:
        return
    text = message.text.strip()
    # Plain aliases (no slash) — common when users type "help" / "помощь"
    if text.lower() in {"help", "помощь", "команды", "commands"}:
        await cmd_help(message)
        return
    if message.text.startswith("/"):
        await message.answer("Неизвестная команда. /help")
        return
    try:
        async with thinking_pulse(message, kind="text"):
            data = await api_post(
                "/api/v1/channels/telegram/message",
                {"telegram_user_id": _tg_id(message), "text": message.text},
                # Long craft jobs (decks/docs/code) may take many minutes
                timeout=900.0,
            )
        await _send_reply(message, data)
    except httpx.HTTPStatusError as exc:
        detail = ""
        try:
            detail = exc.response.json().get("detail") or ""
        except Exception:  # noqa: BLE001
            detail = exc.response.text[:300]
        if exc.response.status_code == 423:
            await message.answer(f"🔒 Hub заблокирован.\n{detail}\nOwner: /unlock")
        elif exc.response.status_code == 499:
            await message.answer("⏹ Запрос прерван (/abort).")
        else:
            await message.answer(f"Error {exc.response.status_code}: {detail or exc}")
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
