"""Versioned API/event envelopes — no ORM types."""

from ai_hub_core.contracts.compatibility import CompatibilityError, assert_compatible
from ai_hub_core.contracts.events import EVENT_SCHEMA_VERSION, EventEnvelope

__all__ = [
    "EVENT_SCHEMA_VERSION",
    "EventEnvelope",
    "CompatibilityError",
    "assert_compatible",
]
