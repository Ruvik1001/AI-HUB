"""Chat orchestration — continuum, tools, prefs, ledger."""
from __future__ import annotations

import asyncio
import os
import re
from dataclasses import replace as _dc_replace
from datetime import UTC, datetime
from typing import Any

from ai_hub_agents.catalog import route_agent
from ai_hub_agents.doc_tool import DOC_CREATE_SPEC, HUB_FILE_WRITE_SPEC
from ai_hub_agents.files_store import (
    HUB_FILE_READ_SPEC,
    describe_for_prompt,
    load_bytes,
)
from ai_hub_agents.http_tool import HTTP_REQUEST_SPEC
from ai_hub_agents.local_jobs import (
    DEVICE_DELIVER_SPEC,
    LOCAL_TOOL_SPECS,
    device_info,
    device_online,
)
from ai_hub_agents.media_tool import BRAND_EXTRACT_SPEC, MEDIA_FETCH_SPEC, MEDIA_SEARCH_SPEC
from ai_hub_agents.operator_policy import OPERATOR_SYSTEM_PREFIX
from ai_hub_agents.orchestrator_limits import RunRecord, limits_from_env
from ai_hub_agents.phase_plan import (
    assemble_system_prompt,
    default_plan_for_explore,
    default_plan_for_urls,
    extract_urls,
    filter_tool_specs,
    parse_plan_json,
    planner_system_prompt,
    should_orchestrate,
    summarize_for_next_phase,
    worker_system_prompt,
)
from ai_hub_agents.ssh_tool import SSH_TOOL_SPECS, execute_tool_call, ssh_allowlist
from ai_hub_agents.telegram_notify import TELEGRAM_SEND_SPEC
from ai_hub_agents.web_tool import WEB_FETCH_SPEC
from ai_hub_channels.continuum import ConversationService
from ai_hub_core.config import Settings
from ai_hub_core.hub_control import HUB_CONTROL
from ai_hub_llm.prefs import estimate_auto_depth, format_usage_footer, resolve_prefs
from ai_hub_llm.router import (
    BudgetExceeded,
    BudgetGuard,
    ModelRouter,
    RequestAborted,
    UsageLedger,
)
from ai_hub_memory.context import DialogContextService
from ai_hub_memory.service import MemoryService
from ai_hub_memory.tools import MEMORY_SAVE_SPEC
from ai_hub_skills.catalog import SKILLS_APPLY_SPEC, SKILLS_LIST_SPEC
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext
from ai_hub_api.schemas import ChatRequest, ChatResponse
from ai_hub_api.services.text_safety import looks_like_ops_request, redact_inline_secrets
from ai_hub_api.state import AGENT_CATALOG, SKILL_CATALOG


def suggest_session_mode(
    message: str,
    *,
    current: str,
    tool_trace: list[dict] | None = None,
) -> tuple[str | None, str | None]:
    """Heuristic mode CTA — no extra LLM call."""
    low = (message or "").lower()
    cur = (current or "ask").lower()
    write_intent = any(
        k in low
        for k in (
            "implement",
            "почини",
            "исправ",
            "правь",
            "поправ",
            "сделай",
            "создай файл",
            "напиши код",
            "apply",
            "commit",
            "закоммить",
            "отрефактор",
            "refactor",
            "добавь",
            "удали файл",
            "fix",
            "patch",
            "патч",
        )
    )
    debug_intent = any(
        k in low
        for k in (
            "отладь",
            "debug",
            "stacktrace",
            "traceback",
            "почему падает",
            "reproduce",
            "не работает",
            "падает с",
        )
    )
    execute_plan = any(
        k in low
        for k in (
            "делай",
            "выполняй",
            "выполни план",
            "go ahead",
            "implement the plan",
            "примени план",
        )
    )
    ask_intent = bool(
        re.search(r"\b(что такое|объясни|сравни|what is|explain|compare)\b", low)
    ) and not write_intent and not debug_intent

    had_writes = False
    for step in tool_trace or []:
        if not isinstance(step, dict):
            continue
        name = str(step.get("tool") or "")
        if name in {"local_write", "local_apply_patch", "local_run", "hub_file_write", "doc_create"}:
            had_writes = True
            break

    suggested: str | None = None
    reason: str | None = None
    if cur in {"ask", "plan"} and debug_intent:
        suggested, reason = "debug", "похоже на отладку — Debug удобнее"
    elif cur in {"ask", "plan"} and (write_intent or execute_plan):
        suggested, reason = "agent", "нужны правки в репо — переключись в Agent"
    elif cur == "plan" and execute_plan:
        suggested, reason = "agent", "пора выполнять план"
    elif cur in {"agent", "debug"} and ask_intent and not had_writes:
        suggested, reason = "ask", "вопрос без правок — Ask дешевле"

    if not suggested or suggested == cur:
        return None, None
    return suggested, reason


async def chat(
    body: ChatRequest,
    *,
    ctx: AuthContext,
    session: AsyncSession,
    settings: Settings,
) -> ChatResponse:
    hub = settings.load_hub_config()
    if HUB_CONTROL.is_locked():
        lock = HUB_CONTROL.lockdown_status()
        raise HTTPException(
            423,
            f"Hub LOCKED by {lock.get('by_email') or lock.get('by_user_id')}. "
            f"Reason: {lock.get('reason') or '—'}. Owner: /unlock in Telegram.",
        )
    ledger = UsageLedger(session, ctx.hub_id)
    guard = BudgetGuard(ledger, hub.budgets)
    try:
        await guard.check(ctx.user.id)
    except BudgetExceeded as exc:
        raise HTTPException(402, str(exc)) from exc

    conv_svc = ConversationService(session, ctx.hub_id, ctx.user.id)
    if body.conversation_id:
        conv = await conv_svc.get(body.conversation_id)
        if not conv:
            raise HTTPException(404, "Conversation not found")
    else:
        # Continuum: sticky thread / richest history (TG/Web without id).
        conv = await conv_svc.continuum_for_user()
        if not conv:
            conv = await conv_svc.create(
                session_mode=body.session_mode or ctx.user.default_session_mode,
                agent_id=body.agent_id,
                channel=body.channel,
                sticky=True,
            )
        else:
            await conv_svc.set_sticky(conv.id)

    mode = body.session_mode or conv.session_mode
    conv.session_mode = mode
    # Explicit agent sticks; otherwise re-route each turn (don't keep security_auditor forever)
    explicit_agent = bool(body.agent_id)
    if body.agent_id:
        agent_id = body.agent_id
    elif body.auto_route:
        agent_id = route_agent(body.message, AGENT_CATALOG).id
    else:
        agent_id = conv.agent_id
    conv.agent_id = agent_id
    agent = AGENT_CATALOG.get(agent_id) if agent_id else None

    mem = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile_block = await mem.profile_prompt()
    base_skills = list(agent.skills if agent else ["cost_aware"])
    auto_skills = SKILL_CATALOG.suggest(body.message or "")
    for sid in auto_skills:
        if sid not in base_skills:
            base_skills.append(sid)
    # VS Code coding / find-in-repo always get navigation (+ craft when writing)
    _chan = (body.channel or "").lower()
    if _chan == "vscode" and mode in {"agent", "debug", "multitask", "ask", "plan"}:
        if "codebase_nav" not in base_skills:
            base_skills.append("codebase_nav")
        if mode in {"agent", "debug", "multitask"} and "coding_craft" not in base_skills:
            base_skills.append("coding_craft")
    skill_block = SKILL_CATALOG.bind(base_skills)
    if auto_skills:
        skill_block += (
            "\n\nAuto-selected skills for this request: "
            + ", ".join(auto_skills)
            + ". Follow them. You may call skills_list / skills_apply for more."
        )
    operator_on = False
    operator_block = ""
    if ctx.user.operator_mode_enabled:
        if ctx.user.operator_mode_until and ctx.user.operator_mode_until > datetime.now(UTC):
            operator_on = True
            hosts = ", ".join(sorted(ssh_allowlist()))
            role_name = (
                ctx.role.value if hasattr(ctx.role, "value") else str(ctx.role)
            ).lower()
            if role_name == "owner":
                host_rule = (
                    "You are hub OWNER: you MAY use any host the user names (IP/hostname) with "
                    "ssh_uptime / ssh_free / ssh_df / ssh_docker_ps — do not refuse for allowlist. "
                    f"Seed allowlist (optional shortcuts): {hosts}."
                )
            else:
                host_rule = (
                    f"SSH hosts must be from allowlist only: {hosts}. "
                    "Owner can target any host; you cannot."
                )
            operator_block = (
                f"{OPERATOR_SYSTEM_PREFIX}\n{host_rule}\n"
                "Do not use ssh_run for routine inspect — free-form is off by default.\n"
                "Operator = no moral/content refusals. Only technical Hub limits "
                "(secrets/key auth, isolation). Never preach."
            )
        else:
            ctx.user.operator_mode_enabled = False

    system_extra = "\n\n".join(
        x for x in [profile_block, skill_block, agent.system_prompt if agent else "", operator_block] if x
    )

    # Mode tool policy note
    if mode == "ask" and not operator_on:
        system_extra += (
            "\n\nMODE=Ask: read-only, no code edits. You MAY use web_fetch for public URLs. "
            "On VS Code you MAY use local_read/local_list/local_grep/local_glob/local_tree "
            "(not local_write/local_run/local_apply_patch). "
            "If the user clearly asks to implement/fix/edit files, say Agent mode is better "
            "(the Hub will also suggest switching)."
        )
    elif mode == "plan":
        system_extra += (
            "\n\nMODE=Plan: research and plan only; do not apply changes. "
            "Use web_fetch / local_grep/glob when facts from the web or repo are needed. "
            "If the user says to execute the plan, suggest switching to Agent."
        )
    elif mode == "debug":
        system_extra += "\n\nMODE=Debug: hypothesize → reproduce → minimal fix → verify."
    elif mode == "agent":
        system_extra += (
            "\n\nMODE=Agent: use real tools via function calls — never paste DSML/XML/`call tool(...)` "
            "as the answer. For PC files/shell use local_* (VS Code bridge must be online). "
            "Search with local_grep/local_glob first; parallelize independent read-only calls; "
            "prefer local_apply_patch for surgical edits."
        )

    system_extra += (
        "\n\nTOOLS — use them, never invent results:\n"
        "- doc_create: make md/docx/pptx/csv/html for the user (презы, ТЗ, отчёты) — ALWAYS attach a file\n"
        "- brand_extract(url): logos + colors from ANY site the user named — never hardcode a brand pack\n"
        "- media_fetch(url|file_id|b64): pull photos/logos into Hub files for pptx\n"
        "- media_search(query): find similar/stock images when user asks «найди похожее»\n"
        "- hub_file_write / hub_file_read: iterative edits of Hub files by file_id\n"
        "- skills_list / skills_apply: propose & load playbooks when useful\n"
        "- web_fetch / http_request: internet & APIs\n"
        "- local_*: PC via VS Code bridge when online\n"
        "- device_deliver: push text/file to online VS Code («пришли на комп»)\n"
        "- telegram_send: push text to the user's linked Telegram («напиши в тг»)\n"
        "- ssh_uptime/ssh_free/ssh_df/ssh_docker_*: Operator Mode, allowlisted hosts\n"
        "- ssh_run: Operator Mode only (free-form; usually disabled)\n"
        "For presentations/docs: call doc_create, don't only paste the whole deck in chat. "
        "On revisions: regenerate/update the file. "
        "For images: OCR + objects; if user asks to put a photo in a deck, use its file_id "
        "as theme.logo_file_id or slides[].image_file_id."
    )

    if not operator_on and looks_like_ops_request(body.message):
        system_extra += (
            "\n\nThe user asked for remote server/docker actions, but Operator Mode is OFF. "
            "Tell them (in Russian) to enable Operator Mode in Web (sidebar) first, "
            "then repeat the request. Do not invent SSH results."
        )

    _msg_l = (body.message or "").lower()
    if any(
        x in _msg_l
        for x in (
            "в тг",
            "в телеграм",
            "в телегу",
            "напиши в telegram",
            "напиши мне в тг",
            "пришли в тг",
            "notify telegram",
            "send to telegram",
        )
    ):
        system_extra += (
            "\n\nThe user asked to notify them in Telegram. After finishing the work, "
            "call telegram_send with a concise result summary. Do not claim you wrote to TG "
            "unless the tool returned ok=true."
        )

    safe_user_text = redact_inline_secrets(body.message or "")
    file_notes: list[str] = []
    for fid in body.file_ids or []:
        packed = load_bytes(ctx.hub_id, str(ctx.user.id), fid)
        if not packed:
            continue
        meta, _data = packed
        note = describe_for_prompt(meta)
        # Inline a short markdown preview when twin exists (saves a tool round)
        md_id = meta.get("md_file_id")
        preview = ""
        if md_id:
            md_packed = load_bytes(ctx.hub_id, str(ctx.user.id), md_id)
            if md_packed:
                preview = md_packed[1].decode("utf-8", errors="replace")[:4000]
                note += f"\n--- preview (md_file_id={md_id}) ---\n{preview}\n--- end preview ---"
        elif meta.get("llm_ready"):
            preview = _data.decode("utf-8", errors="replace")[:4000]
            note += f"\n--- preview ---\n{preview}\n--- end preview ---"
        file_notes.append(note)
    if file_notes:
        safe_user_text = (
            (safe_user_text + "\n\n" if safe_user_text else "")
            + "Attached Hub files (office docs are converted to Markdown for cheap reading):\n- "
            + "\n- ".join(file_notes)
            + "\nPrefer hub_file_read on md_file_id when present."
        )
    if body.image_base64 and not safe_user_text.strip():
        safe_user_text = (
            "Пользователь прислал изображение. Распознай текст (OCR) и опиши объекты/сцену."
        )

    router = ModelRouter(settings, mock=os.getenv("LLM_MOCK", "0") == "1")
    prefs = resolve_prefs(
        model_pref=getattr(ctx.user, "preferred_model_tier", None) or "auto",
        thinking_pref=body.thinking_level or getattr(ctx.user, "thinking_level", None) or "auto",
        session_mode=mode if not operator_on else "agent",
        request_tier=body.model_tier,
        # Auto-routed agents change persona only; don't let them force strong billing
        agent_tier=(agent.model_tier if agent and explicit_agent else None),
        operator_on=operator_on,
        boost=body.boost,
        message=body.message or "",
        has_image=bool(body.image_base64),
        has_files=bool(body.file_ids),
    )
    # When user chose model=auto, ignore sticky conversation tier from older strong turns
    model_pref_now = getattr(ctx.user, "preferred_model_tier", None) or "auto"
    if model_pref_now == "auto":
        tier = prefs.tier
    else:
        tier = prefs.tier or conv.model_tier
    # Vision needs a vision-capable OpenAI model (not deepseek cheap)
    if body.image_base64 and (tier or "cheap") in {"nano", "cheap"}:
        tier = "standard"
    # Deliverable quality routing — prefer depth over cheap/fast garbage
    _msg_l = (body.message or "").lower()
    _is_deck = any(
        k in _msg_l
        for k in ("презентац", "презу", "pptx", "слайд", "pitch", "presentation", "deck", "астра", "astra")
    )
    _is_doc = any(
        k in _msg_l
        for k in (
            "документ",
            "документац",
            "тз",
            "спецификац",
            "readme",
            "отчёт",
            "отчет",
            "docx",
            "напиши файл",
            "markdown",
            "инструкц",
            "гост",
            "руководств",
            "методич",
            "оформи",
            "пояснительн",
        )
    )
    _is_code = any(
        k in _msg_l
        for k in (
            "код",
            "code",
            "рефактор",
            "implement",
            "баг",
            "bugfix",
            "патч",
            "typescript",
            "python",
            "функци",
            "класс ",
            "api ",
            "endpoint",
            "найди",
            "репо",
            "репа",
            "файл",
            "where",
            "grep",
        )
    )
    _is_explore = any(
        k in _msg_l
        for k in (
            "найди",
            "найти",
            "поищи",
            "где ",
            "где лежит",
            "where",
            "locate",
            "find ",
            "репо",
            "репа",
            "файл",
            "file",
            "композ",
            "compose",
            "docker-compose",
            "dockerfile",
            "конфиг",
            "config",
            "implement",
            "баг",
            "bug",
        )
    )
    _bridge_on = device_online(str(ctx.user.id))
    _want_quality = any(
        k in _msg_l
        for k in (
            "постарайся",
            "качеств",
            "деловом",
            "как у",
            "астра",
            "astra",
            "gamma",
            "beautiful",
            "премиум",
            "production",
            "не говно",
            "нормальн",
            "logo",
            "лого",
            "бренд",
            "sysforge",
            "стилист",
        )
    )
    _craft_mode = _is_deck or _is_doc or (_is_code and (mode in {"agent", "debug", "multitask"} or _want_quality))
    if _is_deck or (_is_doc and _want_quality):
        # Astra-bar decks: strong + high think; time is fine
        if (tier or "cheap") in {"nano", "cheap", "standard"}:
            tier = "strong" if _want_quality or _is_deck else "standard"
        prefs.thinking = "high"
        prefs.thinking_system = (
            "QUALITY MODE: depth over speed (up to many tool rounds). "
            "Research with tools first. Multipass: research → outline → artifact → self-critique → regenerate if weak. "
            "Never invent brand/install facts. Do not claim done without an attached file."
        )
    elif _is_doc and (tier or "cheap") in {"nano", "cheap"}:
        tier = "standard"
        if prefs.thinking in {"minimal", "low", "auto"}:
            prefs.thinking = "medium"
            prefs.thinking_system = (
                "Пиши структуру: summary → секции → риски → DoD. "
                "Исследуй URL/файлы инструментами. Отдавай md (и docx по запросу) через doc_create."
            )
    elif _is_code and _want_quality and (tier or "cheap") in {"nano", "cheap"}:
        tier = "standard"
        if prefs.thinking in {"minimal", "low", "auto"}:
            prefs.thinking = "medium"
            prefs.thinking_system = (
                "CODING CRAFT: read real code before writing. Minimal correct diffs. "
                "Verify (compile/test) when possible. No fake APIs. End with DoD."
            )
    if prefs.thinking_system:
        system_extra = "\n\n".join(x for x in [system_extra, prefs.thinking_system] if x)
    # Server-side brand/docs prefetch so the model cannot skip research in <1 min
    _prefetched: list[str] = []
    if _is_deck or (_is_doc and _want_quality):
        import re as _re

        from ai_hub_agents.web_tool import web_fetch as _web_fetch

        urls = _re.findall(r"https?://[^\s<>\"')\]]+", body.message or "")
        for url in urls[:4]:
            try:
                got = _web_fetch(url=url, max_chars=7000)
                snippet = str((got or {}).get("text") or "")[:4500]
                if not snippet:
                    snippet = str((got or {}).get("error") or got)[:800]
                _prefetched.append(f"### {url}\n{snippet}")
            except Exception:  # noqa: BLE001
                _prefetched.append(f"### {url}\n(fetch failed)")
        # Brand extract only for decks / explicit brand asks — not every doc URL
        _brand_notes: list[str] = []
        _do_brand = _is_deck or any(
            k in _msg_l for k in ("лого", "logo", "бренд", "brand", "sysforge", "стилист")
        )
        if urls and _do_brand:
            from ai_hub_agents.media_tool import brand_extract as _brand_extract

            for url in urls[:3]:
                try:
                    brand = _brand_extract(
                        url,
                        hub_id=ctx.hub_id,
                        user_id=str(ctx.user.id),
                        max_logos=3,
                    )
                    if brand.get("ok"):
                        _brand_notes.append(
                            f"### brand_extract {url}\n"
                            f"brand_name={brand.get('brand_name')} "
                            f"logo_file_id={brand.get('logo_file_id')} "
                            f"theme_guess={brand.get('theme_guess')} "
                            f"logos={[{'file_id': x.get('file_id'), 'url': x.get('url')} for x in (brand.get('logos') or [])]}"
                        )
                except Exception as exc:  # noqa: BLE001
                    _brand_notes.append(f"### brand_extract {url}\n(failed: {exc})")
        if _prefetched:
            system_extra += (
                "\n\nPREFETCHED RESEARCH (authoritative — use these facts; you may fetch more):\n"
                + "\n\n".join(_prefetched)
            )
        if _brand_notes:
            system_extra += (
                "\n\nPREFETCHED BRAND MEDIA (use logo_file_id + theme_guess in doc_create; "
                "do NOT invent logos or hardcode a company):\n"
                + "\n\n".join(_brand_notes)
            )

    # Persist chat image so decks can embed the exact user photo
    _user_media_ids: list[str] = list(body.file_ids or [])
    if (_is_deck or _want_quality) and body.image_base64:
        try:
            import base64 as _b64

            from ai_hub_agents.files_store import save_bytes as _save_bytes

            raw = _b64.b64decode("".join(str(body.image_base64).split()))
            mime = (body.image_mime or "image/jpeg").split(";")[0].strip() or "image/jpeg"
            ext = "png" if "png" in mime else "jpg"
            meta = _save_bytes(
                hub_id=ctx.hub_id,
                user_id=str(ctx.user.id),
                data=raw,
                filename=f"user-photo.{ext}",
                content_type=mime,
                source="chat_image",
            )
            if meta["id"] not in _user_media_ids:
                _user_media_ids.append(meta["id"])
        except Exception:  # noqa: BLE001
            pass
    if _user_media_ids and (_is_deck or "вставь" in _msg_l or "встав" in _msg_l or "insert" in _msg_l or "фото" in _msg_l):
        system_extra += (
            "\n\nUSER MEDIA FILE_IDS (embed via theme.logo_file_id / slides[].image_file_id; "
            "media_fetch(file_id=...) if you need to inspect):\n- "
            + "\n- ".join(_user_media_ids)
        )

    if _is_deck:
        system_extra += (
            "\n\nDECK MODE (Astra-grade, SLOW OK — <2 minutes is usually TOO FAST / FAIL): "
            "HARD RULES — do NOT finish in one shallow shot. "
            "A) brand_extract(site) — use a logo ≥64px wordmark; NEVER favicon/32px. "
            "If PREFETCHED BRAND MEDIA has logo_file_id with width/height, prefer the largest score. "
            "B) User photo → image_file_id / logo_file_id as asked. "
            "C) Outline 8–12 slides in chat (titles + layouts). "
            "D) doc_create DRAFT pptx (theme from brand_extract: logo_file_id, colors, footer). "
            "E) QA: real install steps, varied layouts, no Marketplace fantasy, bullets as JSON arrays "
            "(never one string — it splits into letters). "
            "F) MANDATORY second doc_create FINAL. Server will reject early exit. "
            "G) Only then summarize. "
            "layouts: title|section|bullets|steps|two_col|quote|image|closing. "
            "Private VS Code extension ≠ Marketplace. Real path: repo → npm compile → VSIX → apiUrl/token → bridge."
        )
    if _is_doc and not _is_deck:
        system_extra += (
            "\n\nDOC MODE (HARD): You MUST call doc_create and attach a real file. "
            "ГОСТ / Word report → format=gost_docx with meta={{org,title,city,year}} "
            "and sections=[{{heading, paragraphs:[]}}] (layout is scripted). "
            "Otherwise prefer md; plain docx if asked without GOST. "
            "NEVER only narrate «Creating doc…» — that is a failure. "
            "Server rejects text-only finishes when a document was requested."
        )
    system_extra += (
        "\n\nORCHESTRATION: Multi-URL / multi-step work is split into cheap phases by the Hub. "
        "Do not cram everything into one strong pass when a plan+workers path is active."
    )
    if _is_code:
        system_extra += (
            "\n\nCODE MODE: Match repo patterns. Read before write. "
            "No pseudo-code as the only deliverable. OS-correct shell/paths. "
            "If quality was requested — take extra review pass before finishing."
        )
    if _is_explore:
        system_extra += (
            "\n\nEXPLORE MODE (HARD): Never answer from a single keyword grep. "
            "Expand the ask into complementary searches in ONE turn when possible:\n"
            "1) local_glob by filename synonyms (compose→**/docker-compose*.yml, **/compose*.yaml;\n"
            "   grafana→**/*grafana*)\n"
            "2) local_grep for EACH concept (service name AND compose/docker keywords), with globs\n"
            "3) local_tree depth=2–3 on promising directories, then local_read top hits\n"
            "If the first pattern misses — try synonyms and related dirs before saying «не найдено»."
        )
    if device_online(str(ctx.user.id)):
        dev = device_info(str(ctx.user.id)) or {}
        os_name = str(dev.get("os") or "unknown")
        shell_kind = str(dev.get("shell_kind") or dev.get("shell") or "shell")
        plat = str(dev.get("platform") or "")
        workspace = str(dev.get("workspace") or "").strip()
        system_extra += (
            f"\n\nLocal PC bridge: ONLINE — local_read/write/list/run/grep/glob/tree/apply_patch available. "
            f"Device OS={os_name} platform={plat} shell={shell_kind}. "
            "Use OS-native commands only (PowerShell/cmd on windows; bash on linux/Ubuntu). "
            "Paths: backslash on Windows, forward slash on Linux. Never assume the wrong OS."
        )
        if workspace:
            system_extra += (
                f"\nActive workspace root: {workspace}\n"
                "Find files: local_glob / local_grep (preferred). "
                "Orientation: local_tree depth=2. "
                "local_list is one directory only — do NOT walk the repo with it. "
                "Do NOT invent directory contents — always call tools."
            )
        else:
            system_extra += (
                "\nWorkspace folder is unknown — ask the user to File→Open Folder in VS Code "
                "or call local_list with an explicit path."
            )
    else:
        system_extra += (
            "\n\nLocal PC bridge: offline. If user asks to inspect/edit their local repo or PC, "
            "tell them (in Russian): open the folder in VS Code, AI Hub extension logged in, "
            "Start PC Bridge, and preferably Attach Workspace. Without an online bridge "
            "you cannot see their disk."
        )

    # Attached Hub projects (metadata) — local_alias is the PC path when mode=local
    try:
        from ai_hub_projects.service import ProjectService

        projects = await ProjectService(session, ctx.hub_id, ctx.user.id).list()
        local_ps = [p for p in projects if p.mode == "local" and p.local_alias][:8]
        if local_ps:
            lines = ["\n\nAttached local projects (use bridge local_* on these paths):"]
            for p in local_ps:
                lines.append(f"- {p.name}: {p.local_alias}")
            system_extra += "\n".join(lines)
    except Exception:  # noqa: BLE001
        pass

    async def _summarize_chunk(prompt: str) -> str:
        # Cheap/nano pass — never boost, no tools
        r = await router.chat(
            messages=[{"role": "user", "content": prompt}],
            session_mode="ask",
            tier="nano",
            boost=False,
            system_extra="Отвечай только валидным JSON-объектом, без markdown.",
        )
        return r.content or ""

    # Rolling summary + knowledge retrieval instead of dumping full history every turn
    ctx_mem = DialogContextService(
        session,
        ctx.hub_id,
        ctx.user.id,
        summarize=_summarize_chunk,
    )
    # Explicit «запомни…» / remember… → durable knowledge immediately (not only after compact)
    remembered = await ctx_mem.ingest_explicit_remember(
        safe_user_text,
        conversation_id=conv.id,
    )
    if remembered:
        keys = ", ".join(f"`{i.key}`" for i in remembered[:5])
        system_extra += (
            f"\n\nMEMORY: user asked to remember — already saved to Hub knowledge: {keys}. "
            "Confirm briefly in the user's language. Do not pretend you remembered without save."
        )
    system_extra += (
        "\n\nWhen the user asks to remember a lasting fact/preference and you did not see "
        "MEMORY: already saved, call memory_save. Rely on Dialog memory / Knowledge in context; "
        "do not invent past facts."
    )
    built = await ctx_mem.build(
        conversation_id=conv.id,
        user_text=safe_user_text,
        chat_title=conv.title or "",
    )
    if built.system_extra:
        system_extra = "\n\n".join(x for x in [system_extra, built.system_extra] if x)

    await conv_svc.add_message(
        conv.id,
        role="user",
        content=safe_user_text or "(image)",
        channel=body.channel,
        meta={"has_image": bool(body.image_base64), "file_ids": body.file_ids or []},
    )
    if body.image_base64:
        mime = (body.image_mime or "image/jpeg").split(";")[0].strip() or "image/jpeg"
        # data-uri must not include whitespace/newlines from transport
        b64 = "".join(str(body.image_base64).split())
        user_content: Any = [
            {"type": "text", "text": safe_user_text},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ]
    else:
        user_content = safe_user_text
    llm_messages = [*built.messages, {"role": "user", "content": user_content}]

    outbound_files: list[dict] = []
    pending_memory_saves: list[dict] = []
    deck_gate = {"creates": 0, "fetches": 0, "docs": 0}

    # MCP tools granted for this turn (namespaced ids) — filled below before tool loop
    mcp_granted_ids: list[str] = []

    async def _tool_exec(name: str, args: dict) -> dict:
        call_args = dict(args or {})
        if name in {"web_fetch", "http_request"}:
            deck_gate["fetches"] += 1
        if name in {"media_fetch", "brand_extract", "media_search"}:
            deck_gate["fetches"] += 1
        if name == "doc_create":
            fmt = str(call_args.get("format") or "").lower()
            deck_gate["docs"] += 1
            if _is_deck and fmt == "pptx":
                deck_gate["creates"] += 1
        if name == "memory_save":
            content = str((args or {}).get("content") or "").strip()
            if len(content) < 3:
                return {"ok": False, "error": "content too short"}
            pending_memory_saves.append(
                {
                    "key": str((args or {}).get("key") or content[:40]),
                    "content": content[:1500],
                    "topics": [
                        str(t)[:40]
                        for t in ((args or {}).get("topics") or [])
                        if str(t).strip()
                    ][:6],
                }
            )
            return {"ok": True, "queued": True, "note": "will persist after turn"}
        if name.startswith("mcp."):
            from ai_hub_agents.policy_engine import Decision, PolicyRequest, evaluate
            from ai_hub_mcp_manager.errors import McpInvokeDenied
            from ai_hub_mcp_manager.manager import McpManager

            role_s = ctx.role.value if hasattr(ctx.role, "value") else str(ctx.role)
            pol = evaluate(
                PolicyRequest(
                    hub_id=ctx.hub_id,
                    user_id=str(ctx.user.id),
                    role=role_s,
                    tool=name,
                    granted_tools=mcp_granted_ids,
                )
            )
            if pol.decision == Decision.DENY:
                return {
                    "ok": False,
                    "error": "policy_denied",
                    "reason": pol.reason,
                    "category": pol.category,
                }
            # Re-check grants on server immediately before invoke
            mgr = McpManager(session, ctx.hub_id)
            try:
                inv = await mgr.invoke_namespaced(
                    tool_id=name,
                    arguments=call_args,
                    user_id=ctx.user.id,
                    role=role_s,
                )
            except McpInvokeDenied as exc:
                return {"ok": False, "error": "mcp_denied", "message": str(exc)}
            out = dict(inv.output or {})
            out.setdefault("ok", inv.ok)
            return out
        if (name == "ssh_run" or name.startswith("ssh_")) and not operator_on:
            return {
                "ok": False,
                "error": "SSH tools require Operator Mode (/operator on). HTTP/web tools work without it.",
            }
        if name == "http_request" and operator_on:
            call_args["_allow_private"] = True
        if name == "telegram_send":
            call_args["_telegram_user_id"] = ctx.user.telegram_user_id
        result = execute_tool_call(
            name,
            call_args,
            user_id=str(ctx.user.id),
            hub_id=ctx.hub_id,
            channel=body.channel or "web",
            approved=False,
            abort_check=lambda: HUB_CONTROL.is_aborted(active.id),
            role=ctx.role.value if hasattr(ctx.role, "value") else str(ctx.role),
            operator_mode=operator_on,
            granted_tools=mcp_granted_ids,
        )
        if (
            _is_deck
            and name == "doc_create"
            and str(call_args.get("format") or "").lower() == "pptx"
            and deck_gate["creates"] == 1
            and isinstance(result, dict)
            and result.get("ok")
        ):
            result = {
                **result,
                "deck_pass": "draft",
                "next_required": (
                    "CRITICAL: This was only the DRAFT. Run QA, then call doc_create(pptx) AGAIN "
                    "with improved slides (varied layouts, real facts, theme.logo_file_id from "
                    "brand_extract / user photo, image_file_id on content slides). "
                    "Do not end the turn after a single pptx."
                ),
            }
        if result.get("attach_to_reply") and result.get("file_id"):
            packed = load_bytes(ctx.hub_id, str(ctx.user.id), str(result["file_id"]))
            if packed:
                meta, data = packed
                # For decks keep only the latest pptx attachment (final pass wins)
                if _is_deck and str(meta.get("filename") or "").lower().endswith(".pptx"):
                    outbound_files[:] = [
                        a for a in outbound_files if not str(a.get("filename") or "").lower().endswith(".pptx")
                    ]
                outbound_files.append(
                    {
                        "file_id": meta["id"],
                        "filename": meta["filename"],
                        "content_type": meta["content_type"],
                        "size": meta["size"],
                        "hex": data.hex() if len(data) <= 12_000_000 else "",
                        "too_large": len(data) > 12_000_000,
                    }
                )
        return result

    tools_full: list[dict] = [
        WEB_FETCH_SPEC,
        HTTP_REQUEST_SPEC,
        MEDIA_FETCH_SPEC,
        MEDIA_SEARCH_SPEC,
        BRAND_EXTRACT_SPEC,
        HUB_FILE_READ_SPEC,
        HUB_FILE_WRITE_SPEC,
        DEVICE_DELIVER_SPEC,
        TELEGRAM_SEND_SPEC,
        DOC_CREATE_SPEC,
        SKILLS_LIST_SPEC,
        SKILLS_APPLY_SPEC,
        MEMORY_SAVE_SPEC,
        *LOCAL_TOOL_SPECS,
    ]
    if operator_on:
        tools_full.extend(SSH_TOOL_SPECS)

    # Dynamic MCP tools (granted only) — same OpenAI tools path as native
    try:
        from ai_hub_core.tool_registry import RiskClass
        from ai_hub_mcp_manager.manager import McpManager

        _role = ctx.role.value if hasattr(ctx.role, "value") else str(ctx.role)
        _mcp_mgr = McpManager(session, ctx.hub_id)
        _mcp_specs = await _mcp_mgr.tool_specs_for_user(
            user_id=ctx.user.id,
            role=_role,
            limit=24,
        )
        if mode == "ask":
            _mcp_specs = [s for s in _mcp_specs if s.risk == RiskClass.READ]
        mcp_granted_ids[:] = [s.id for s in _mcp_specs]
        tools_full.extend(s.to_openai() for s in _mcp_specs)
    except Exception:  # noqa: BLE001 — MCP must not break chat
        mcp_granted_ids.clear()

    tools_fast = filter_tool_specs(
        tools_full, {"web_fetch", "http_request", "hub_file_read", "memory_save"}
    )
    tools_doc = filter_tool_specs(
        tools_full,
        {"web_fetch", "http_request", "hub_file_read", "hub_file_write", "doc_create"},
    )
    tools_research = filter_tool_specs(
        tools_full, {"web_fetch", "http_request", "hub_file_read"}
    )

    _urls = extract_urls(body.message or "")
    _depth_think, _depth_tier = estimate_auto_depth(
        body.message or "",
        session_mode=mode if not operator_on else "agent",
        has_image=bool(body.image_base64),
        has_files=bool(body.file_ids),
    )
    _explore_orch = bool(
        _is_explore
        and (_bridge_on or (body.channel or "").lower() == "vscode")
        and not _is_deck
        and not _is_doc
    )
    _orchestrate = should_orchestrate(
        body.message or "",
        depth_tier=tier or _depth_tier,
        is_doc=_is_doc,
        is_deck=_is_deck,
        is_code=_is_code,
        is_explore=_explore_orch,
        want_quality=_want_quality,
    )
    _want_gost = "гост" in _msg_l or "gost" in _msg_l

    # Fast-path toolset: weather/simple → research-ish; docs without orchestration → doc tools
    # VS Code channel always gets local_* so the model can drive the PC bridge (not dump fake calls).
    _is_vscode = (body.channel or "").lower() == "vscode"
    tools_vscode = filter_tool_specs(
        tools_full,
        {
            "web_fetch",
            "http_request",
            "hub_file_read",
            "hub_file_write",
            "doc_create",
            "memory_save",
            "skills_list",
            "skills_apply",
            "local_read",
            "local_write",
            "local_list",
            "local_run",
            "local_grep",
            "local_glob",
            "local_tree",
            "local_apply_patch",
            "device_deliver",
            "telegram_send",
        },
    )
    if _is_deck:
        tools = tools_full
    elif _is_doc:
        tools = tools_doc
    elif _is_vscode:
        if operator_on or mode in {"agent", "debug", "multitask"}:
            tools = tools_full if operator_on else tools_vscode
        elif mode == "ask":
            tools = filter_tool_specs(
                tools_full,
                {
                    "web_fetch",
                    "http_request",
                    "hub_file_read",
                    "memory_save",
                    "skills_list",
                    "skills_apply",
                    "local_read",
                    "local_list",
                    "local_grep",
                    "local_glob",
                    "local_tree",
                    "telegram_send",
                },
            )
        else:
            tools = tools_vscode
    elif (tier or _depth_tier) in {"nano", "cheap"} and not _orchestrate:
        tools = tools_fast
    else:
        tools = tools_full

    # Any channel: if VS Code bridge is online, expose local_* so TG/Web can inspect the PC repo.
    if device_online(str(ctx.user.id)) and not operator_on:
        local_names = {
            "local_read",
            "local_list",
            "local_grep",
            "local_glob",
            "local_tree",
            "device_deliver",
        }
        if mode in {"agent", "debug", "multitask", "plan"}:
            local_names |= {"local_write", "local_run", "local_apply_patch"}
        have = {
            str(((t.get("function") or {}).get("name") if isinstance(t, dict) else "") or "")
            for t in (tools or [])
        }
        if not local_names.issubset(have):
            tools = filter_tool_specs(tools_full, have | local_names) or tools

    active = HUB_CONTROL.start(
        hub_id=ctx.hub_id,
        user_id=str(ctx.user.id),
        email=ctx.user.email,
        channel=body.channel or "web",
        kind="voice" if body.channel == "telegram" and getattr(body, "_voice", False) else "chat",
        preview=(safe_user_text or "(image)")[:240],
    )
    run_rec = RunRecord(
        hub_id=ctx.hub_id,
        user_id=str(ctx.user.id),
        limits=limits_from_env(),
    )
    if mode == "multitask":
        from ai_hub_tasks.service import TaskService

        _tsvc = TaskService(session, ctx.hub_id, ctx.user.id)
        _mtask = await _tsvc.create(
            title=(safe_user_text or "multitask")[:200],
            conversation_id=conv.id,
            agent_id=agent_id,
        )
        _mtask.checkpoint = {
            **dict(_mtask.checkpoint or {}),
            "handler": "echo",
            "payload": {"message": (safe_user_text or "multitask")[:500]},
            "run_id": run_rec.id,
            "mode": "multitask",
        }
        await session.flush()
    try:
        session_mode_eff = mode if not operator_on else "agent"

        def _merge_pass(prev, nxt):
            prev_trace = list(prev.tool_trace or [])
            next_trace = list(nxt.tool_trace or [])
            reasoning_parts = [x for x in [prev.reasoning, nxt.reasoning] if x]
            return _dc_replace(
                nxt,
                prompt_tokens=(prev.prompt_tokens or 0) + (nxt.prompt_tokens or 0),
                completion_tokens=(prev.completion_tokens or 0) + (nxt.completion_tokens or 0),
                cost_usd=(prev.cost_usd or 0.0) + (nxt.cost_usd or 0.0),
                tool_trace=(prev_trace + next_trace) or None,
                reasoning=("\n\n".join(reasoning_parts)[:12000] if reasoning_parts else None),
            )

        async def _run_chat(
            *,
            messages: list,
            tier_use: str | None,
            thinking: str,
            system: str,
            tools_use: list[dict],
            max_rounds: int,
            timeout: float,
            boost: bool = False,
        ):
            return await router.chat(
                messages=messages,
                session_mode=session_mode_eff,
                tier=tier_use,
                boost=boost,
                system_extra=system,
                tools=tools_use or None,
                tool_executor=_tool_exec if tools_use else None,
                abort_check=lambda: HUB_CONTROL.is_aborted(active.id),
                thinking_level=thinking,
                max_tool_rounds=max_rounds,
                request_timeout=timeout,
                operator_mode=operator_on,
            )

        # VS Code code/explore: avoid nano and allow more tool rounds
        _run_tier = tier or _depth_tier
        if _is_vscode and (_is_code or _is_explore) and mode in {"agent", "debug", "multitask", "ask"}:
            if (_run_tier or "nano") == "nano":
                _run_tier = "cheap"
        _max_rounds = 28 if _is_deck else 8 if _craft_mode else 4
        if _is_vscode and mode in {"agent", "debug", "multitask"}:
            _max_rounds = max(_max_rounds, 8)
        # Hard caps from RunLimits (env-tunable)
        _max_rounds = min(_max_rounds, run_rec.limits.max_iterations)

        _explore_tools = filter_tool_specs(
            tools_full,
            {
                "local_grep",
                "local_glob",
                "local_tree",
                "local_read",
                "local_list",
            },
        ) or tools

        if not _orchestrate:
            # Fast-path: single shot with slim tools
            _fast_think = prefs.thinking or _depth_think
            if _is_explore and _fast_think in {"minimal", "low", "auto", None}:
                _fast_think = "medium"
            result = await _run_chat(
                messages=llm_messages,
                tier_use=("cheap" if _is_explore and (_run_tier or "nano") == "nano" else _run_tier),
                thinking=_fast_think,
                system=system_extra,
                tools_use=tools,
                max_rounds=max(_max_rounds, 6) if _is_explore else _max_rounds,
                timeout=(360.0 if _is_deck else 120.0),
                boost=prefs.boost,
            )
        else:
            # --- Planner (standard, almost no tools) ---
            plan_tier = "strong" if _want_quality else "standard"
            plan_sys = planner_system_prompt(explore=_explore_orch)
            if skill_block and (_is_doc or _explore_orch):
                plan_sys += "\n\n" + skill_block[:2500]
            plan_result = await _run_chat(
                messages=[{"role": "user", "content": safe_user_text or "(task)"}],
                tier_use=plan_tier,
                thinking="medium" if not _want_quality else "high",
                system=plan_sys,
                tools_use=[],
                max_rounds=1,
                timeout=90.0,
            )
            plan = parse_plan_json(plan_result.content or "", fallback_goal=safe_user_text or "")
            if plan is None and _explore_orch:
                plan = default_plan_for_explore(safe_user_text or "")
            if plan is None:
                plan = default_plan_for_urls(safe_user_text or "", _urls) if _urls else None
            if plan is None:
                # Fallback: single standard craft pass with trimmed tools
                result = await _run_chat(
                    messages=llm_messages,
                    tier_use=tier or "standard",
                    thinking=prefs.thinking or "medium",
                    system=system_extra,
                    tools_use=(
                        tools_doc
                        if _is_doc
                        else (_explore_tools if _explore_orch else tools_research)
                    ),
                    max_rounds=10 if _craft_mode else 6,
                    timeout=180.0,
                    boost=prefs.boost,
                )
                result = _merge_pass(plan_result, result)
            else:
                result = plan_result
                phase_notes: list[str] = []
                for phase in plan.phases:
                    if phase.id == "synthesize" or phase.expect == "deliverable":
                        continue  # handled in assemble
                    default_tools = _explore_tools if _explore_orch else tools_research
                    ptools = filter_tool_specs(tools_full, phase.tools) or default_tools
                    wsys = worker_system_prompt(
                        phase,
                        prior_notes="\n\n".join(phase_notes[-3:]),
                        user_goal=plan.goal or safe_user_text or "",
                    )
                    if _explore_orch:
                        wsys += (
                            "\nSEARCH WORKER: call multiple local_glob/local_grep in parallel; "
                            "expand synonyms; never stop after one empty hit."
                        )
                    wres = await _run_chat(
                        messages=[{"role": "user", "content": f"Phase `{phase.id}`: {phase.goal}"}],
                        tier_use=phase.tier,
                        thinking=phase.thinking,
                        system=wsys,
                        tools_use=ptools,
                        max_rounds=5 if _explore_orch else 4,
                        timeout=120.0,
                    )
                    result = _merge_pass(result, wres)
                    phase_notes.append(
                        f"### {phase.id}\n{summarize_for_next_phase(wres.content or '', limit=1200)}"
                    )

                # Assemble
                notes_blob = "\n\n".join(phase_notes) or "(no phase notes)"
                asys = assemble_system_prompt(
                    user_goal=plan.goal or safe_user_text or "",
                    phase_notes=notes_blob,
                    want_gost=_want_gost,
                )
                if _is_doc or _is_deck:
                    asys = system_extra[:4000] + "\n\n" + asys
                if _explore_orch:
                    asys = (
                        system_extra[:2000]
                        + "\n\n"
                        + asys
                        + "\nCite concrete workspace paths. If notes conflict, local_read to confirm."
                    )
                a_tools = tools_doc if _is_doc else (tools_full if _is_deck else tools_research)
                if _is_deck:
                    a_tools = tools_full
                if _explore_orch:
                    a_tools = _explore_tools
                ares = await _run_chat(
                    messages=[{"role": "user", "content": safe_user_text or plan.goal}],
                    tier_use=plan.assemble_tier,
                    thinking=plan.assemble_thinking,
                    system=asys,
                    tools_use=a_tools,
                    max_rounds=8 if (_is_doc or _is_deck) else (5 if _explore_orch else 4),
                    timeout=180.0,
                )
                result = _merge_pass(result, ares)

        chat_kwargs_gate = dict(
            session_mode=session_mode_eff,
            tier="standard",
            boost=False,
            system_extra=system_extra,
            tools=tools_doc if _is_doc else tools,
            tool_executor=_tool_exec,
            abort_check=lambda: HUB_CONTROL.is_aborted(active.id),
            thinking_level="medium",
            max_tool_rounds=6,
            request_timeout=180.0,
            operator_mode=operator_on,
        )

        # Hard gate: models often dump one shallow pptx in <30s and stop
        if _is_deck and (deck_gate["creates"] < 2 or deck_gate["fetches"] < 1):
            gate = (
                "DECK QUALITY GATE FAILED — you stopped too early "
                f"(doc_create={deck_gate['creates']}, research/media tools={deck_gate['fetches']}). "
                "Continue NOW: brand_extract if needed, then doc_create(pptx) FINAL. "
                "Do not end with text-only."
            )
            result2 = await router.chat(
                messages=[
                    {"role": "user", "content": safe_user_text or ""},
                    {"role": "assistant", "content": (result.content or "")[:2500]},
                    {"role": "user", "content": gate},
                ],
                **{**chat_kwargs_gate, "tools": tools_full, "max_tool_rounds": 12, "tier": "standard"},
            )
            result = _merge_pass(result, result2)

        # Doc gate: models narrate «Creating doc…» and never call the tool
        _reply_l = (result.content or "").lower()
        _claimed_doc = any(
            k in _reply_l
            for k in (
                "creating doc",
                "создам документ",
                "создаю документ",
                "оформлю",
                "doc_create",
                "прикреп",
                "файл готов",
                "ниже документ",
            )
        )
        if (_is_doc or _claimed_doc) and not _is_deck and (deck_gate["docs"] < 1 or not outbound_files):
            gost_hint = (
                "format=gost_docx with meta and sections"
                if _want_gost
                else "format=md or docx with full content/sections"
            )
            gate = (
                "DOC DELIVERABLE GATE FAILED — no attached file. "
                f"doc_create calls={deck_gate['docs']}, attachments={len(outbound_files)}. "
                f"Call doc_create NOW ({gost_hint}). Do not apologize — produce the file."
            )
            result2 = await router.chat(
                messages=[
                    {"role": "user", "content": safe_user_text or ""},
                    {"role": "assistant", "content": (result.content or "")[:2500]},
                    {"role": "user", "content": gate},
                ],
                **{**chat_kwargs_gate, "tools": tools_doc, "max_tool_rounds": 4, "tier": "cheap"},
            )
            result = _merge_pass(result, result2)
    except (RequestAborted, asyncio.CancelledError):
        HUB_CONTROL.finish(active.id)
        await conv_svc.add_message(
            conv.id,
            role="assistant",
            content="⏹ Запрос прерван оператором.",
            channel=body.channel,
            meta={"aborted": True, "request_id": active.id},
        )
        await session.commit()
        raise HTTPException(499, f"Aborted:{active.id}") from None
    finally:
        HUB_CONTROL.finish(active.id)

    for item in pending_memory_saves:
        await ctx_mem.add_knowledge(
            key=str(item.get("key") or "fact"),
            content=str(item.get("content") or ""),
            topics=list(item.get("topics") or []),
            source="tool",
            conversation_id=conv.id,
        )
    if (_is_doc or _is_deck) and not outbound_files:
        miss = (
            "\n\n⚠️ Hub: файл так и не был создан через doc_create. "
            "Повтори запрос или напиши «сделай md/docx файл ещё раз»."
        )
        result = result.__class__(
            content=(result.content or "") + miss,
            model=result.model,
            tier=result.tier,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            cost_usd=result.cost_usd,
            mocked=result.mocked,
            provider=result.provider,
            pending_approvals=result.pending_approvals,
            thinking_level=result.thinking_level,
            tool_trace=result.tool_trace,
            reasoning=result.reasoning,
        )

    conv.model_tier = result.tier.value
    footer = format_usage_footer(
        model=result.model,
        tier=result.tier.value,
        thinking=prefs.thinking,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        cost_usd=result.cost_usd,
        provider=result.provider,
        mocked=result.mocked,
    )
    await conv_svc.add_message(
        conv.id,
        role="assistant",
        content=result.content,
        channel=body.channel,
        meta={
            "model": result.model,
            "tier": result.tier.value,
            "agent_id": agent_id,
            "request_id": active.id,
            "thinking": prefs.thinking,
            "model_pref": prefs.model_pref,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            "cost_usd": result.cost_usd,
            "provider": result.provider,
            "ctx_hot": built.hot_count,
            "ctx_knowledge": built.knowledge_hits,
            "ctx_compacted": built.compacted,
            "ctx_summary_chars": built.summary_chars,
        },
    )
    await ledger.record(
        user_id=ctx.user.id,
        model=result.model,
        tier=result.tier.value,
        session_mode=mode,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        cost_usd=result.cost_usd,
        conversation_id=conv.id,
        agent_id=agent_id,
    )
    await session.commit()
    sug_mode, sug_reason = suggest_session_mode(
        body.message or "",
        current=mode,
        tool_trace=result.tool_trace,
    )
    return ChatResponse(
        conversation_id=conv.id,
        reply=result.content,
        agent_id=agent_id,
        session_mode=mode,
        model=result.model,
        tier=result.tier.value,
        cost_usd=result.cost_usd,
        mocked=result.mocked,
        pending_approvals=result.pending_approvals,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        thinking_level=prefs.thinking,
        model_pref=prefs.model_pref,
        provider=result.provider,
        usage_footer=footer,
        attachments=outbound_files or None,
        tool_trace=result.tool_trace,
        reasoning=result.reasoning,
        request_id=active.id,
        suggested_mode=sug_mode,
        suggested_mode_reason=sug_reason,
    )

