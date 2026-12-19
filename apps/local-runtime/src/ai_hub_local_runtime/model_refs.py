"""Map catalog / installed ids onto adapter runtime model refs."""

from __future__ import annotations

from pathlib import Path

from ai_hub_local_runtime.fixture_engine import FIXTURE_MODEL
from ai_hub_local_runtime.registry.installer import ModelInstaller
from ai_hub_local_runtime.registry.types import InstalledModel

_FIXTURE_ALIASES = frozenset({FIXTURE_MODEL, "fixture-tiny", "catalog/fixture-tiny"})


def resolve_runtime_model_ref(
    model_ref: str | None,
    *,
    installer: ModelInstaller,
    adapter_name: str,
) -> str | None:
    """Return the adapter-facing model ref for a catalog, installed, or runtime id."""
    if model_ref is None:
        return None
    ref = model_ref.strip()
    if not ref:
        return None
    installed = installer.get_installed(ref)
    if adapter_name == "fixture" and (ref in _FIXTURE_ALIASES or _is_fixture_install(installed)):
        return FIXTURE_MODEL
    if installed is None:
        return ref
    weight = _installed_weight_path(installed)
    if weight is not None:
        return str(weight)
    return ref


def _is_fixture_install(installed: InstalledModel | None) -> bool:
    if installed is None:
        return False
    if installed.id in _FIXTURE_ALIASES:
        return True
    return installed.weight_format == "remote_api" and "fixture" in installed.compatible_runtimes


def _installed_weight_path(installed: InstalledModel) -> Path | None:
    raw = (installed.path or "").strip()
    if not raw:
        return None
    path = Path(raw)
    if path.is_file():
        return path.resolve()
    if path.is_dir():
        ggufs = sorted(path.glob("*.gguf"))
        if ggufs:
            return ggufs[0].resolve()
    return None
