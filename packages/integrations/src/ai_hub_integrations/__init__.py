"""Integration & Event plane — first-party SaaS connectors.

Does not replace MCP. Tokens never enter LLM prompts or JSON configs.
"""

from ai_hub_integrations.contracts import (
    CapabilityManifest,
    ConnectorCapability,
    ConnectorContext,
    ConnectorOp,
    OpResult,
)
from ai_hub_integrations.registry import CONNECTOR_REGISTRY, get_connector, list_connectors

__all__ = [
    "CapabilityManifest",
    "CONNECTOR_REGISTRY",
    "ConnectorCapability",
    "ConnectorContext",
    "ConnectorOp",
    "OpResult",
    "get_connector",
    "list_connectors",
]
