"""Versioned API/event envelopes — no ORM types."""

from ai_hub_core.contracts.compatibility import CompatibilityError, assert_compatible
from ai_hub_core.contracts.events import EVENT_SCHEMA_VERSION, EventEnvelope
from ai_hub_core.contracts.hub_ide import (
    capabilities_contract_block,
    feature_action_allowed,
    load_hub_ide_contract,
    product_in_supported_range,
)

__all__ = [
    "EVENT_SCHEMA_VERSION",
    "EventEnvelope",
    "CompatibilityError",
    "assert_compatible",
    "load_hub_ide_contract",
    "product_in_supported_range",
    "capabilities_contract_block",
    "feature_action_allowed",
]
