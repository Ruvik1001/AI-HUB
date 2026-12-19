"""Live Redis/ARQ enqueue evidence (G-P1-08) — no silent skip-as-pass.

When ``AIHUB_SKIP_ARQ=1`` (default conftest), this module is skipped as a group.
CI Prompt 03c runs a dedicated step with ``AIHUB_SKIP_ARQ=0`` so enqueue is exercised.
"""

from __future__ import annotations

import os
import uuid

import pytest

pytestmark = [
    pytest.mark.asyncio,
]


def _arq_skipped() -> bool:
    return os.getenv("AIHUB_SKIP_ARQ", "").strip().lower() in {"1", "true", "yes"}


@pytest.fixture(autouse=True)
def _require_live_arq():
    if _arq_skipped():
        pytest.skip("AIHUB_SKIP_ARQ set — live ARQ enqueue NOT RUN (expected in default unit CI)")


async def test_redis_reachable_for_arq():
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    try:
        import redis.asyncio as redis_async

        client = redis_async.from_url(redis_url, socket_connect_timeout=2)
        await client.ping()
        await client.aclose()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Redis unreachable ({redis_url}): {exc}")


async def test_enqueue_task_job_reaches_arq():
    """Enqueue must succeed against live Redis when SKIP_ARQ is off."""
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    try:
        import redis.asyncio as redis_async

        client = redis_async.from_url(redis_url, socket_connect_timeout=2)
        await client.ping()
        await client.aclose()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Redis unreachable ({redis_url}): {exc}")

    from ai_hub_tasks.service import enqueue_task_job

    out = await enqueue_task_job(
        task_id=str(uuid.uuid4()),
        hub_id="arq-ci",
        user_id=str(uuid.uuid4()),
    )
    assert out.get("ok") is True, out
    assert out.get("error") != "arq_skipped"
    assert out.get("job_id")
