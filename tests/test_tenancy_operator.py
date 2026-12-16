from ai_hub_core.config import HubMode
from ai_hub_core.tenancy import can_enable_operator_mode


def test_operator_owner_only():
    assert can_enable_operator_mode(role="owner", hub_mode=HubMode.SHARED) is True
    assert can_enable_operator_mode(role="admin", hub_mode=HubMode.SHARED) is False
    assert can_enable_operator_mode(role="member", hub_mode=HubMode.SHARED) is False
    assert can_enable_operator_mode(role="owner", hub_mode=HubMode.DEDICATED) is True
