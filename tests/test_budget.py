from ai_hub_core.config import Settings
from ai_hub_llm.router import ModelRouter, ModelTier


def test_mode_tiers():
    r = ModelRouter(Settings(), mock=True)
    assert r.resolve_tier("ask") == ModelTier.NANO
    assert r.resolve_tier("plan") == ModelTier.CHEAP
    assert r.resolve_tier("agent") == ModelTier.STANDARD
    boosted = r.resolve_tier("ask", boost=True)
    assert boosted == ModelTier.CHEAP
