from __future__ import annotations

import os

# Must run before app imports in test modules that rely on env
os.environ.setdefault("LLM_MOCK", "1")
os.environ.setdefault("JWT_SECRET", "test-secret-at-least-32-bytes-long!!")
os.environ.setdefault("HUB_ID", "test")
# Default to dedicated (supported). Tests that force HUB_MODE=shared must also set
# AIHUB_ALLOW_SHARED_MULTI_TENANT=1 (lab-only; not production readiness).
os.environ.setdefault("HUB_MODE", "dedicated")
os.environ.setdefault("AIHUB_APPROVALS_MEMORY", "1")
os.environ.setdefault("AIHUB_SKIP_ARQ", "1")
os.environ.setdefault("AIHUB_ALLOW_INLINE_TASKS", "1")

