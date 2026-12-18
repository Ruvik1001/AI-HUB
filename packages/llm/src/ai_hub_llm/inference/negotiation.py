"""API versioning and capability negotiation for Local AI contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ai_hub_llm.contracts import ModelCapabilities

# Public wire contract version for Backend ↔ Local Runtime ↔ clients.
LOCAL_AI_API_VERSION = "1.0.0"
# Schema version embedded in TaskRequirements / ModelDescriptor payloads.
CONTRACT_SCHEMA_VERSION = 1
# Oldest schema version this library can still deserialize.
MIN_SUPPORTED_SCHEMA_VERSION = 1
# Oldest API major clients may negotiate against this build.
MIN_SUPPORTED_API_MAJOR = 1


class UnsupportedCapabilityError(Exception):
    """Raised when required capabilities cannot be satisfied — fail closed."""

    def __init__(
        self,
        message: str,
        *,
        missing: list[str] | None = None,
        unknown: list[str] | None = None,
        api_version: str | None = None,
    ) -> None:
        super().__init__(message)
        self.missing = list(missing or [])
        self.unknown = list(unknown or [])
        self.api_version = api_version

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": "unsupported_capability",
            "message": str(self),
            "missing": self.missing,
            "unknown": self.unknown,
            "api_version": self.api_version or LOCAL_AI_API_VERSION,
        }


@dataclass
class NegotiationResult:
    ok: bool
    api_version: str
    agreed_capabilities: list[str] = field(default_factory=list)
    degraded: list[str] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "api_version": self.api_version,
            "agreed_capabilities": list(self.agreed_capabilities),
            "degraded": list(self.degraded),
            "refused": list(self.refused),
            "unknown": list(self.unknown),
            "message": self.message,
        }


# Core ModelCapabilities flags + operational InferenceProvider ops.
KNOWN_CAPABILITY_FLAGS: frozenset[str] = frozenset(
    {
        "tools",
        "streaming",
        "vision",
        "structured_output",
        "reasoning",
        "privacy_local",
        "cancellation",
        "health",
        "capability_discovery",
        "generate",
        "chat_completion",
    }
)

MODEL_CAPABILITY_FLAGS: frozenset[str] = frozenset(
    {
        "tools",
        "streaming",
        "vision",
        "structured_output",
        "reasoning",
        "privacy_local",
    }
)


def parse_api_version(version: str) -> tuple[int, int, int]:
    raw = (version or "").strip().lstrip("v")
    parts = raw.split(".")
    major = int(parts[0]) if parts and parts[0].isdigit() else 0
    minor = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
    patch = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    return major, minor, patch


def assert_compatible_api(client_version: str, server_version: str = LOCAL_AI_API_VERSION) -> None:
    """Raise UnsupportedCapabilityError if major versions diverge."""
    c_maj, _, _ = parse_api_version(client_version)
    s_maj, _, _ = parse_api_version(server_version)
    if c_maj < MIN_SUPPORTED_API_MAJOR or s_maj < MIN_SUPPORTED_API_MAJOR:
        raise UnsupportedCapabilityError(
            f"API version below minimum supported major={MIN_SUPPORTED_API_MAJOR}",
            api_version=server_version,
        )
    if c_maj != s_maj:
        raise UnsupportedCapabilityError(
            f"incompatible API major: client={client_version} server={server_version}",
            api_version=server_version,
        )


def schema_version_compatible(schema_version: int) -> bool:
    return MIN_SUPPORTED_SCHEMA_VERSION <= int(schema_version) <= CONTRACT_SCHEMA_VERSION


def _offered_flag_map(offered: ModelCapabilities | dict[str, Any]) -> dict[str, bool]:
    if isinstance(offered, ModelCapabilities):
        base = offered.to_dict()
        flags = {k: bool(base.get(k)) for k in MODEL_CAPABILITY_FLAGS}
        # Operational ops are not on ModelCapabilities — default False unless caller
        # passes an explicit dict (adapters must set them when truly supported).
        for op in ("cancellation", "health", "capability_discovery", "generate", "chat_completion"):
            flags[op] = False
        return flags
    flags: dict[str, bool] = {}
    for k in KNOWN_CAPABILITY_FLAGS:
        if k in offered:
            flags[k] = bool(offered[k])
        elif k in MODEL_CAPABILITY_FLAGS:
            flags[k] = False
        else:
            flags[k] = False
    return flags


def negotiate_capabilities(
    required: list[str] | None,
    offered: ModelCapabilities | dict[str, Any],
    *,
    client_api_version: str = LOCAL_AI_API_VERSION,
    server_api_version: str = LOCAL_AI_API_VERSION,
    allow_degrade: list[str] | None = None,
) -> NegotiationResult:
    """Agree on capabilities; unknown flags are refused (never silently ignored).

    Optional capabilities listed in ``allow_degrade`` may be dropped with a
    ``degraded`` entry when the provider lacks them — hard requirements still fail.
    """
    try:
        assert_compatible_api(client_api_version, server_api_version)
    except UnsupportedCapabilityError as exc:
        return NegotiationResult(
            ok=False,
            api_version=server_api_version,
            refused=list(required or []),
            message=str(exc),
        )

    offered_map = _offered_flag_map(offered)
    degrade_set = {str(x).lower().strip() for x in (allow_degrade or [])}
    required_list = [str(x).lower().strip() for x in (required or []) if str(x).strip()]

    unknown: list[str] = []
    missing: list[str] = []
    degraded: list[str] = []
    agreed: list[str] = []

    for flag in required_list:
        if flag not in KNOWN_CAPABILITY_FLAGS:
            unknown.append(flag)
            continue
        if offered_map.get(flag):
            agreed.append(flag)
        elif flag in degrade_set:
            degraded.append(flag)
        else:
            missing.append(flag)

    refused = list(dict.fromkeys([*missing, *unknown]))
    ok = not refused
    if unknown:
        msg = f"unknown_capabilities:{','.join(unknown)}"
    elif missing:
        msg = f"missing_capabilities:{','.join(missing)}"
    elif degraded:
        msg = f"degraded:{','.join(degraded)}"
    else:
        msg = "ok"

    return NegotiationResult(
        ok=ok,
        api_version=server_api_version,
        agreed_capabilities=agreed,
        degraded=degraded,
        refused=refused,
        unknown=unknown,
        message=msg,
    )


def require_capabilities(
    required: list[str] | None,
    offered: ModelCapabilities | dict[str, Any],
    **kwargs: Any,
) -> NegotiationResult:
    """Negotiate and raise UnsupportedCapabilityError on hard failure."""
    result = negotiate_capabilities(required, offered, **kwargs)
    if not result.ok:
        raise UnsupportedCapabilityError(
            result.message or "capability negotiation failed",
            missing=[x for x in result.refused if x not in result.unknown],
            unknown=result.unknown,
            api_version=result.api_version,
        )
    return result
