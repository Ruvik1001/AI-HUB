"""Post-change scans — secrets, basic static checks; redacted reports."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ai_hub_integrations.coding_agent.policy import scrub_untrusted_text

_SECRET = re.compile(
    r"(?i)(ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|sk-[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)


def secret_scan_files(workspace: Path, rel_paths: list[str]) -> dict[str, Any]:
    findings: list[dict[str, str]] = []
    for rel in rel_paths:
        p = workspace / rel
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if _SECRET.search(text):
            findings.append({"path": rel, "kind": "secret_like"})
    return {
        "ok": len(findings) == 0,
        "findings": findings,
        "scanner": "aihub_secret_scan_v1",
    }


def redact_report(report: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in report.items():
        if isinstance(v, str):
            out[k], _ = scrub_untrusted_text(v, max_len=8000)
        elif isinstance(v, dict):
            out[k] = redact_report(v)
        elif isinstance(v, list):
            out[k] = [redact_report(x) if isinstance(x, dict) else x for x in v]
        else:
            out[k] = v
    return out
