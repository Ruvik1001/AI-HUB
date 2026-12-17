from ai_hub_skills.permissions import validate_manifest


def test_skill_manifest_ok():
    m, errs = validate_manifest(
        {"id": "cost_aware", "name": "Cost", "permissions": ["prompt", "memory.read"]}
    )
    assert errs == []
    assert m is not None
    assert m.id == "cost_aware"


def test_skill_manifest_rejects_unknown_perm():
    m, errs = validate_manifest({"id": "x", "name": "X", "permissions": ["root.shell"]})
    assert m is None
    assert any("unknown permission" in e for e in errs)
