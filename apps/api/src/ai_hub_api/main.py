"""API entrypoint — thin wiring only. Domain lives in routers/ + services/."""
from __future__ import annotations

from ai_hub_api.factory import create_app

app = create_app()


def create_app_alias():
    """Backward-compatible name used by some deploy scripts."""
    return create_app()
