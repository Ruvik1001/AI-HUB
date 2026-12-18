"""Client Device Gateway — Hub assigns inference to user workstations (outbound-only)."""

from ai_hub_agents.device_gateway.gateway import (
    ClientDeviceGateway,
    get_gateway,
    reset_gateway_for_tests,
)
from ai_hub_agents.device_gateway.types import (
    DeviceAvailability,
    DeviceKind,
    DeviceRecord,
    ResourcePolicy,
)

__all__ = [
    "ClientDeviceGateway",
    "DeviceAvailability",
    "DeviceKind",
    "DeviceRecord",
    "ResourcePolicy",
    "get_gateway",
    "reset_gateway_for_tests",
]
