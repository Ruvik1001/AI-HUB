"""Backward-compatible re-export — ownership moved to ai_hub_core.tool_markup.

Model-gateway (llm) must not depend on agents; agents may re-export for call sites.
"""

from __future__ import annotations

from ai_hub_core.tool_markup import (
    extract_tool_calls_from_content,
    looks_like_tool_markup,
    strip_tool_markup,
)

__all__ = [
    "extract_tool_calls_from_content",
    "looks_like_tool_markup",
    "strip_tool_markup",
]
