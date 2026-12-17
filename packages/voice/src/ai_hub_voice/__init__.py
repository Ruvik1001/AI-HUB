from __future__ import annotations

from typing import Any

from ai_hub_voice.intent import VoiceIntent, detect_voice_intent, should_reply_with_voice

__all__ = [
    "VoiceIntent",
    "detect_voice_intent",
    "should_reply_with_voice",
    "transcribe_audio",
    "synthesize_ogg_opus",
]


def __getattr__(name: str) -> Any:
    # Lazy: STT/TTS need optional [runtime] deps (faster-whisper / piper / av).
    if name == "transcribe_audio":
        from ai_hub_voice.stt import transcribe_audio

        return transcribe_audio
    if name == "synthesize_ogg_opus":
        from ai_hub_voice.tts import synthesize_ogg_opus

        return synthesize_ogg_opus
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
