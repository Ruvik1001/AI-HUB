from __future__ import annotations

import re
from dataclasses import dataclass

_FORCE_VOICE = re.compile(
    r"(?i)("
    r"ответь\s+голосом|"
    r"отвечай\s+голосом|"
    r"скажи\s+голосом|"
    r"голосом\s*,?\s*пожалуйста|"
    r"voice\s+reply|"
    r"reply\s+(with\s+)?voice|"
    r"speak\s+(the\s+)?answer|"
    r"озвучь|"
    r"в\s+голосе"
    r")"
)

_FORCE_TEXT = re.compile(
    r"(?i)("
    r"ответь\s+текстом|"
    r"только\s+текстом|"
    r"без\s+голоса|"
    r"text\s+only|"
    r"reply\s+(with\s+)?text"
    r")"
)


@dataclass(frozen=True)
class VoiceIntent:
    text: str
    force_voice: bool = False
    force_text: bool = False


def detect_voice_intent(raw: str) -> VoiceIntent:
    """Strip voice/text directives from user text and return flags for this turn."""
    text = (raw or "").strip()
    force_voice = bool(_FORCE_VOICE.search(text))
    force_text = bool(_FORCE_TEXT.search(text))
    cleaned = _FORCE_VOICE.sub(" ", text)
    cleaned = _FORCE_TEXT.sub(" ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" \t\n\r,.;:")
    return VoiceIntent(text=cleaned or text, force_voice=force_voice, force_text=force_text)


def should_reply_with_voice(
    *,
    mode: str,
    input_was_voice: bool,
    force_voice: bool,
    force_text: bool,
) -> bool:
    if force_text:
        return False
    if force_voice:
        return True
    mode = (mode or "off").lower()
    if mode == "on":
        return True
    if mode == "mirror" and input_was_voice:
        return True
    return False
