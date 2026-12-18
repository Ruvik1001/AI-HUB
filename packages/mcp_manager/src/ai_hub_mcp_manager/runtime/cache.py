"""Tool discovery cache — TTL + invalidation on config/grant/version change."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any


def discovery_fingerprint(config: dict[str, Any], transport: str) -> str:
    """Stable hash of connection-relevant config (excludes cache/health blobs)."""
    safe = {
        k: v
        for k, v in (config or {}).items()
        if not str(k).startswith("_")
        and k
        not in {
            "timeout",
            "timeouts",
        }
    }
    payload = json.dumps({"t": transport, "c": safe}, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


@dataclass
class DiscoveryCache:
    fingerprint: str
    fetched_at: float
    ttl_seconds: float
    protocol_version: str | None = None
    server_info: dict[str, Any] = field(default_factory=dict)
    tools: list[dict[str, Any]] = field(default_factory=list)
    resources: list[dict[str, Any]] = field(default_factory=list)
    prompts: list[dict[str, Any]] = field(default_factory=list)
    grant_epoch: int = 0

    def fresh(self, *, fingerprint: str, grant_epoch: int, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        if self.fingerprint != fingerprint:
            return False
        if self.grant_epoch != grant_epoch:
            return False
        return (now - self.fetched_at) <= self.ttl_seconds


def cache_ttl_seconds(config: dict[str, Any] | None) -> float:
    cfg = config or {}
    raw = cfg.get("discovery_ttl_seconds")
    if raw is not None:
        return max(5.0, float(raw))
    sb = cfg.get("sandbox") if isinstance(cfg.get("sandbox"), dict) else {}
    if isinstance(sb, dict) and sb.get("discovery_ttl_seconds") is not None:
        return max(5.0, float(sb["discovery_ttl_seconds"]))
    return 300.0  # 5 minutes default


def read_cache(config: dict[str, Any] | None) -> DiscoveryCache | None:
    blob = (config or {}).get("_discovery_cache")
    if not isinstance(blob, dict):
        return None
    try:
        return DiscoveryCache(
            fingerprint=str(blob["fingerprint"]),
            fetched_at=float(blob["fetched_at"]),
            ttl_seconds=float(blob.get("ttl_seconds") or 300),
            protocol_version=blob.get("protocol_version"),
            server_info=dict(blob.get("server_info") or {}),
            tools=list(blob.get("tools") or []),
            resources=list(blob.get("resources") or []),
            prompts=list(blob.get("prompts") or []),
            grant_epoch=int(blob.get("grant_epoch") or 0),
        )
    except (KeyError, TypeError, ValueError):
        return None


def write_cache(config: dict[str, Any], cache: DiscoveryCache) -> None:
    config["_discovery_cache"] = {
        "fingerprint": cache.fingerprint,
        "fetched_at": cache.fetched_at,
        "ttl_seconds": cache.ttl_seconds,
        "protocol_version": cache.protocol_version,
        "server_info": cache.server_info,
        "tools": cache.tools,
        "resources": cache.resources,
        "prompts": cache.prompts,
        "grant_epoch": cache.grant_epoch,
    }


def invalidate_discovery(config: dict[str, Any] | None, *, bump_grant_epoch: bool = False) -> dict[str, Any]:
    """Drop cached tools; optionally bump grant epoch so stale cache cannot revive."""
    cfg = dict(config or {})
    cfg.pop("_discovery_cache", None)
    # Keep last known tools marked stale for diagnostics — do not silently clear without status
    if bump_grant_epoch:
        cfg["_grant_epoch"] = int(cfg.get("_grant_epoch") or 0) + 1
    cfg["_discovery_stale"] = True
    return cfg


def grant_epoch(config: dict[str, Any] | None) -> int:
    return int((config or {}).get("_grant_epoch") or 0)
