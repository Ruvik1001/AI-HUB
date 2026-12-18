"""Selection policies — Privacy First never clouds; Cloud Only never local."""

from __future__ import annotations

from ai_hub_local_runtime.scheduler.types import SelectionPolicy


def _as_policy(policy: SelectionPolicy | str) -> SelectionPolicy:
    return policy if isinstance(policy, SelectionPolicy) else SelectionPolicy(str(policy))


def cloud_fallback_allowed(policy: SelectionPolicy | str) -> bool:
    p = _as_policy(policy)
    if p == SelectionPolicy.PRIVACY_FIRST:
        return False
    if p == SelectionPolicy.CLOUD_ONLY:
        return True  # cloud is the only path
    if p == SelectionPolicy.MANUAL:
        return False  # manual stays on chosen local model / fail
    return True  # auto / performance / economy may suggest cloud when no local fit


def prefer_quality(policy: SelectionPolicy | str) -> bool:
    p = _as_policy(policy)
    return p in {SelectionPolicy.PERFORMANCE, SelectionPolicy.AUTO}


def prefer_economy(policy: SelectionPolicy | str) -> bool:
    return _as_policy(policy) == SelectionPolicy.ECONOMY


def local_selection_enabled(policy: SelectionPolicy | str) -> bool:
    return _as_policy(policy) != SelectionPolicy.CLOUD_ONLY
