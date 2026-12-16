from __future__ import annotations

import os

# Must run before app imports in test modules that rely on env
os.environ.setdefault("LLM_MOCK", "1")
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("HUB_ID", "test")
os.environ.setdefault("HUB_MODE", "shared")
