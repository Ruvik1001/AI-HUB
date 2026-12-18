"""Authoritative VERSION file wiring."""

from __future__ import annotations

import sys
from pathlib import Path

from ai_hub_core.version import is_prerelease, product_version

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from pep440_map import product_to_pep440  # noqa: E402


def test_version_file_matches_helper():
    raw = (ROOT / "VERSION").read_text(encoding="utf-8").strip().splitlines()[0].strip()
    assert product_version() == raw
    assert is_prerelease(raw) is True


def test_pep440_map_pilot():
    assert product_to_pep440("0.2.0-pilot") == "0.2.0a0"
    assert product_to_pep440("1.0.0-rc.2") == "1.0.0rc2"
    assert product_to_pep440("1.2.3") == "1.2.3"


def test_check_version_script():
    import subprocess

    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_version.py")],
        cwd=ROOT,
        check=False,
    )
    assert r.returncode == 0
