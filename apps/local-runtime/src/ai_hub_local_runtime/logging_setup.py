"""Structured-ish logging for the Runtime process (own files, not IDE logs)."""

from __future__ import annotations

import logging
import sys
from pathlib import Path


def setup_logging(*, level: str = "INFO", log_dir: Path | None = None) -> logging.Logger:
    logger = logging.getLogger("ai_hub_local_runtime")
    logger.handlers.clear()
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False
    fmt = logging.Formatter(
        "%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    logger.addHandler(sh)
    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_dir / "runtime.log", encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    return logger
