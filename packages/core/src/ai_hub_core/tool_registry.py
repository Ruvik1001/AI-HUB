"""Provider-neutral tool registry contract (native / mcp / local_bridge / connector)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class ToolKind(str, Enum):
    NATIVE = "native"
    MCP = "mcp"
    LOCAL_BRIDGE = "local_bridge"
    CONNECTOR = "connector"


class RiskClass(str, Enum):
    READ = "read"
    WRITE_REVERSIBLE = "write_reversible"
    EXECUTE = "execute"
    EXTERNAL_SEND = "external_send"
    PRODUCTION_CHANGE = "production_change"


@dataclass
class ToolSpec:
    """Unified description exposed to ModelRouter (OpenAI tools shape via to_openai())."""

    id: str
    display_name: str
    description: str
    kind: ToolKind
    input_schema: dict[str, Any] = field(default_factory=lambda: {"type": "object", "properties": {}})
    output_schema: dict[str, Any] | None = None
    provider: str = "hub"
    server_id: str | None = None
    server_name: str | None = None
    transport: str | None = None
    execution_location: str = "api"
    risk: RiskClass = RiskClass.READ
    requires_approval: bool = False
    timeout_seconds: float = 60.0
    idempotent: bool = False
    scopes: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_openai(self) -> dict[str, Any]:
        schema = dict(self.input_schema or {"type": "object", "properties": {}})
        if "type" not in schema:
            schema["type"] = "object"
        return {
            "type": "function",
            "function": {
                "name": self.id,
                "description": (self.description or self.display_name)[:500],
                "parameters": schema,
            },
        }

    def to_public_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["kind"] = self.kind.value
        d["risk"] = self.risk.value
        return d


def mcp_tool_id(server_name: str, tool_name: str) -> str:
    """Stable namespaced id: mcp.<server>.<tool> (sanitized)."""
    sn = _slug(server_name)
    tn = _slug(tool_name, allow_dot=False)
    return f"mcp.{sn}.{tn}"


def parse_mcp_tool_id(tool_id: str) -> tuple[str, str] | None:
    """Return (server_slug, tool_name) or None if not mcp.*."""
    if not tool_id.startswith("mcp."):
        return None
    parts = tool_id.split(".", 2)
    if len(parts) < 3:
        return None
    return parts[1], parts[2]


def _slug(value: str, *, allow_dot: bool = True) -> str:
    out = []
    for ch in (value or "").strip():
        if ch.isalnum() or ch in {"_", "-"} or (allow_dot and ch == "."):
            out.append(ch.lower() if ch.isalpha() else ch)
        else:
            out.append("_")
    s = "".join(out).strip("._-") or "unnamed"
    return s[:64]


def infer_mcp_risk(tool_name: str, annotations: dict[str, Any] | None = None) -> RiskClass:
    """Heuristic risk from name/annotations; mutating defaults to write_reversible."""
    ann = annotations or {}
    if ann.get("readOnlyHint") is True:
        return RiskClass.READ
    if ann.get("destructiveHint") is True:
        return RiskClass.PRODUCTION_CHANGE
    low = (tool_name or "").lower()
    if any(k in low for k in ("delete", "drop", "destroy", "rm_", "remove")):
        return RiskClass.PRODUCTION_CHANGE
    if any(k in low for k in ("send", "email", "slack", "notify", "post_message")):
        return RiskClass.EXTERNAL_SEND
    if any(k in low for k in ("run", "exec", "shell", "deploy", "apply")):
        return RiskClass.EXECUTE
    if any(k in low for k in ("write", "create", "update", "put", "patch", "set_")):
        return RiskClass.WRITE_REVERSIBLE
    return RiskClass.READ
