"""Recover tool calls from provider content when structured tool_calls are missing.

Some gateways (RouterAI/Qwen-style) emit DSML / XML tool markup inside `message.content`
instead of OpenAI `tool_calls`. Without this, Hub treats the markup as the final reply
and never executes SSH.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

# OpenAI-ish XML tool call blocks
_TOOL_CALL_XML = re.compile(
    r"<tool_call>\s*(\{.*?\})\s*</tool_call>",
    re.I | re.S,
)
_FUNCTION_CALL_XML = re.compile(
    r"<function(?:_call)?\s+name=[\"'](\w+)[\"'][^>]*>(.*?)</function(?:_call)?>",
    re.I | re.S,
)
# DSML / invoke name="ssh_run" … parameter host is … / <parameter name="host">
_DSML_INVOKE = re.compile(
    r"(?:DSML\s*)?invoke\s+name=[\"'](\w+)[\"'](.*?)(?=(?:(?:DSML\s*)?invoke\s+name=)|$)",
    re.I | re.S,
)
_PARAM_IS = re.compile(
    r"(?:parameter|param)\s+(\w+)\s+is\s+(.*?)(?=(?:(?:parameter|param)\s+\w+\s+is\s+)|$)",
    re.I | re.S,
)
_PARAM_TAG = re.compile(
    r"<parameter\s+name=[\"'](\w+)[\"']\s*>(.*?)</parameter>",
    re.I | re.S,
)
_JSON_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.I | re.S)


def _as_openai_tool_call(name: str, arguments: dict[str, Any]) -> dict:
    return {
        "id": f"parsed_{uuid.uuid4().hex[:12]}",
        "type": "function",
        "function": {
            "name": name,
            "arguments": json.dumps(arguments, ensure_ascii=False),
        },
    }


def _parse_args_blob(blob: str) -> dict[str, Any]:
    blob = (blob or "").strip()
    if not blob:
        return {}
    # JSON object
    if blob.startswith("{"):
        try:
            data = json.loads(blob)
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            pass
    # <parameter name="x">y</parameter>
    tagged = {m.group(1): m.group(2).strip() for m in _PARAM_TAG.finditer(blob)}
    if tagged:
        return tagged
    # parameter x is y
    kv = {m.group(1): m.group(2).strip() for m in _PARAM_IS.finditer(blob)}
    if kv:
        return kv
    return {}


def extract_tool_calls_from_content(content: str | None) -> list[dict]:
    """Return OpenAI-shaped tool_calls parsed from free-form model content."""
    text = content or ""
    if not text.strip():
        return []
    found: list[dict] = []

    for m in _TOOL_CALL_XML.finditer(text):
        try:
            data = json.loads(m.group(1))
        except json.JSONDecodeError:
            continue
        name = str(data.get("name") or data.get("function") or "")
        args = data.get("arguments") or data.get("parameters") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {"raw": args}
        if name:
            found.append(_as_openai_tool_call(name, args if isinstance(args, dict) else {}))

    for m in _FUNCTION_CALL_XML.finditer(text):
        name, body = m.group(1), m.group(2)
        args = _parse_args_blob(body)
        if name:
            found.append(_as_openai_tool_call(name, args))

    for m in _DSML_INVOKE.finditer(text):
        name, body = m.group(1), m.group(2)
        # Prefer JSON fence inside body
        fence = _JSON_FENCE.search(body)
        if fence:
            try:
                args = json.loads(fence.group(1))
                if not isinstance(args, dict):
                    args = {}
            except json.JSONDecodeError:
                args = _parse_args_blob(body)
        else:
            args = _parse_args_blob(body)
        if name:
            found.append(_as_openai_tool_call(name, args))

    # Dedupe by (name, arguments)
    uniq: list[dict] = []
    seen: set[str] = set()
    for tc in found:
        key = f"{tc['function']['name']}:{tc['function']['arguments']}"
        if key in seen:
            continue
        seen.add(key)
        uniq.append(tc)
    return uniq


def strip_tool_markup(content: str | None) -> str:
    """Remove tool markup from assistant text for display."""
    text = content or ""
    text = _TOOL_CALL_XML.sub("", text)
    text = _FUNCTION_CALL_XML.sub("", text)
    text = _DSML_INVOKE.sub("", text)
    text = re.sub(r"[|\s]*DSML[|\s]*", " ", text, flags=re.I)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
