"""Catalog ids with slashes must load and chat through Local Runtime."""

from __future__ import annotations

from pathlib import Path

from ai_hub_local_runtime.model_refs import resolve_runtime_model_ref
from ai_hub_local_runtime.registry.registry import ModelRegistry


def test_fixture_catalog_id_resolves_to_runtime_model(tmp_path: Path) -> None:
    registry = ModelRegistry(tmp_path, active_adapter="fixture")
    registry.install("catalog/fixture-tiny", confirm_install=True, confirm_license=True)
    resolved = resolve_runtime_model_ref(
        "catalog/fixture-tiny",
        installer=registry.installer,
        adapter_name="fixture",
    )
    assert resolved == "fixture-tiny"


def test_unknown_runtime_id_is_unchanged(tmp_path: Path) -> None:
    registry = ModelRegistry(tmp_path, active_adapter="fixture")
    assert (
        resolve_runtime_model_ref(
            "fixture-tiny", installer=registry.installer, adapter_name="fixture"
        )
        == "fixture-tiny"
    )


def test_installed_gguf_resolves_to_weight_path(tmp_path: Path) -> None:
    registry = ModelRegistry(tmp_path, active_adapter="llamacpp")
    weight = tmp_path / "tiny.gguf"
    weight.write_bytes(b"GGUF\x00fake-weights-for-test")
    registry.installer.install_user_file(
        src=weight,
        model_id="user/tiny",
        name="tiny",
        version="1",
        license_name="MIT",
        checksum_sha256=None,
        confirm_install=True,
        confirm_license=True,
        license_requires_accept=False,
    )
    resolved = resolve_runtime_model_ref(
        "user/tiny",
        installer=registry.installer,
        adapter_name="llamacpp",
    )
    assert resolved is not None
    assert Path(resolved).is_file()
