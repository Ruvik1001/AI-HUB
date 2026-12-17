from __future__ import annotations

import os

# Must run before app imports in test modules that rely on env
os.environ.setdefault("LLM_MOCK", "1")
os.environ.setdefault("JWT_SECRET", "test-secret-at-least-32-bytes-long!!")
os.environ.setdefault("HUB_ID", "test")
os.environ.setdefault("HUB_MODE", "shared")
os.environ.setdefault("AIHUB_APPROVALS_MEMORY", "1")
os.environ.setdefault("AIHUB_SKIP_ARQ", "1")
os.environ.setdefault("AIHUB_ALLOW_INLINE_TASKS", "1")

