"""LLM tool specs for durable user knowledge (user-wide across chats/channels)."""

from __future__ import annotations

MEMORY_SAVE_SPEC = {
    "type": "function",
    "function": {
        "name": "memory_save",
        "description": (
            "Save a durable fact about the user/project into Hub knowledge "
            "(shared across Telegram/Web/VS Code). Use when the user asks to "
            "remember something, or when you learn a lasting preference/fact. "
            "Do NOT save one-off trivia (weather, random docker ps)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "key": {
                    "type": "string",
                    "description": "Short slug key, e.g. preferred-stack",
                },
                "content": {
                    "type": "string",
                    "description": "The durable fact to store (1–2 sentences).",
                },
                "topics": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional search tags",
                },
            },
            "required": ["content"],
        },
    },
}

MEMORY_SEARCH_SPEC = {
    "type": "function",
    "function": {
        "name": "memory_search",
        "description": "Search the user's durable Hub knowledge by keyword.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer"},
            },
            "required": ["query"],
        },
    },
}
