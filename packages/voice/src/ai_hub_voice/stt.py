from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

logger = logging.getLogger("ai_hub_voice.stt")

_MODELS_DIR = Path(os.getenv("VOICE_MODELS_DIR", "/data/voice-models"))
_WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")
_WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
_WHISPER_COMPUTE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")


@lru_cache(maxsize=1)
def _whisper():
    from faster_whisper import WhisperModel

    cache = str(_MODELS_DIR / "whisper")
    Path(cache).mkdir(parents=True, exist_ok=True)
    logger.info(
        "Loading Whisper model=%s device=%s compute=%s",
        _WHISPER_MODEL,
        _WHISPER_DEVICE,
        _WHISPER_COMPUTE,
    )
    return WhisperModel(
        _WHISPER_MODEL,
        device=_WHISPER_DEVICE,
        compute_type=_WHISPER_COMPUTE,
        download_root=cache,
    )


def _to_wav(audio: bytes, suffix: str = ".ogg") -> Path:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found — required for STT")
    tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    wav = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tmp.close()
    wav.close()
    Path(tmp.name).write_bytes(audio)
    try:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                tmp.name,
                "-ar",
                "16000",
                "-ac",
                "1",
                wav.name,
            ],
            check=False,
            capture_output=True,
        )
        if proc.returncode != 0:
            err = (proc.stderr or b"").decode("utf-8", errors="replace")[-500:]
            raise RuntimeError(f"ffmpeg convert failed: {err}")
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return Path(wav.name)


def _wav_to_float32(wav_path: Path) -> np.ndarray:
    """Load mono PCM wav as float32 in [-1, 1] — avoids PyAV (broken with av>=19)."""
    with wave.open(str(wav_path), "rb") as wf:
        n = wf.getnframes()
        sr = wf.getframerate()
        sw = wf.getsampwidth()
        ch = wf.getnchannels()
        raw = wf.readframes(n)
    if sw == 2:
        pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        pcm = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise RuntimeError(f"unsupported wav sample width={sw}")
    if ch > 1:
        pcm = pcm.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        # ffmpeg already forces 16k; keep a guard
        raise RuntimeError(f"expected 16kHz wav, got {sr}")
    return pcm


def transcribe_audio(audio: bytes, *, language: str | None = "ru") -> str:
    """Transcribe Telegram/OGG/Opus (or wav/mp3) bytes → text."""
    if not audio:
        return ""
    wav_path = _to_wav(audio)
    try:
        samples = _wav_to_float32(wav_path)
        model = _whisper()
        # Pass ndarray so faster-whisper skips PyAV decode_audio (av 19 incompatible).
        segments, info = model.transcribe(
            samples,
            language=language,
            vad_filter=True,
            beam_size=1,
        )
        parts = [seg.text.strip() for seg in segments if seg.text and seg.text.strip()]
        text = " ".join(parts).strip()
        logger.info(
            "STT ok lang=%s duration=%.1fs chars=%d",
            getattr(info, "language", language),
            getattr(info, "duration", 0.0) or 0.0,
            len(text),
        )
        return text
    finally:
        wav_path.unlink(missing_ok=True)
