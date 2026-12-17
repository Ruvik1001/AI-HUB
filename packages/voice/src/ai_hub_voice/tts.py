from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
import urllib.request
import wave
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger("ai_hub_voice.tts")

_MODELS_DIR = Path(os.getenv("VOICE_MODELS_DIR", "/data/voice-models"))
_PIPER_VOICE = os.getenv("PIPER_VOICE", "ru_RU-dmitri-medium")
_MAX_CHARS = int(os.getenv("TTS_MAX_CHARS", "900"))

# HuggingFace piper-voices layout
_VOICE_URLS = {
    "ru_RU-dmitri-medium": (
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/dmitri/medium/ru_RU-dmitri-medium.onnx",
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/dmitri/medium/ru_RU-dmitri-medium.onnx.json",
    ),
    "ru_RU-irina-medium": (
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/irina/medium/ru_RU-irina-medium.onnx",
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/irina/medium/ru_RU-irina-medium.onnx.json",
    ),
}


def _ensure_voice_files(name: str) -> Path:
    voice_dir = _MODELS_DIR / "piper"
    voice_dir.mkdir(parents=True, exist_ok=True)
    onnx = voice_dir / f"{name}.onnx"
    meta = voice_dir / f"{name}.onnx.json"
    if onnx.exists() and meta.exists():
        return onnx
    urls = _VOICE_URLS.get(name)
    if not urls:
        raise RuntimeError(f"Unknown PIPER_VOICE={name}; known: {list(_VOICE_URLS)}")
    logger.info("Downloading Piper voice %s …", name)
    urllib.request.urlretrieve(urls[0], onnx)
    urllib.request.urlretrieve(urls[1], meta)
    return onnx


@lru_cache(maxsize=1)
def _piper_voice():
    try:
        from piper_tts import PiperVoice
    except ImportError:  # older piper-tts
        from piper import PiperVoice  # type: ignore

    path = _ensure_voice_files(_PIPER_VOICE)
    logger.info("Loading Piper voice %s", path)
    return PiperVoice.load(str(path))


def _prepare_text(text: str) -> str:
    cleaned = (text or "").strip()
    # Drop markdown-ish noise for speech
    for ch in ("*", "`", "#", "|", ">", "_"):
        cleaned = cleaned.replace(ch, "")
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > _MAX_CHARS:
        cleaned = cleaned[:_MAX_CHARS].rsplit(" ", 1)[0] + "…"
    return cleaned


def _wav_to_ogg_opus(wav_path: Path) -> bytes:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found — required for TTS")
    ogg = tempfile.NamedTemporaryFile(suffix=".ogg", delete=False)
    ogg.close()
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(wav_path),
                "-c:a",
                "libopus",
                "-b:a",
                "48k",
                "-vbr",
                "on",
                "-application",
                "voip",
                ogg.name,
            ],
            check=True,
            capture_output=True,
        )
        return Path(ogg.name).read_bytes()
    finally:
        Path(ogg.name).unlink(missing_ok=True)


def synthesize_ogg_opus(text: str) -> bytes:
    """Synthesize Russian (or configured) speech → Ogg/Opus bytes for Telegram voice."""
    spoken = _prepare_text(text)
    if not spoken:
        return b""
    voice = _piper_voice()
    wav_tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    wav_tmp.close()
    wav_path = Path(wav_tmp.name)
    try:
        with wave.open(str(wav_path), "wb") as wav_file:
            voice.synthesize_wav(spoken, wav_file)
        audio = _wav_to_ogg_opus(wav_path)
        logger.info("TTS ok chars=%d bytes=%d", len(spoken), len(audio))
        return audio
    finally:
        wav_path.unlink(missing_ok=True)
