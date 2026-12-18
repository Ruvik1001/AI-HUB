"""ModelRegistry facade for Local Inference Runtime."""

from __future__ import annotations

from pathlib import Path

from ai_hub_local_runtime.registry.catalog import ModelCatalog
from ai_hub_local_runtime.registry.installer import ModelInstaller
from ai_hub_local_runtime.registry.storage import ModelStorage
from ai_hub_local_runtime.registry.types import (
    CatalogEntry,
    InstallJob,
    InstallPreview,
    InstalledModel,
    StorageInfo,
)


class ModelRegistry:
    def __init__(
        self,
        data_dir: Path,
        *,
        active_adapter: str = "fixture",
        allowed_host_suffixes: tuple[str, ...] | None = None,
    ) -> None:
        self.storage = ModelStorage(data_dir)
        self.catalog = ModelCatalog(self.storage.catalog_dir)
        self.installer = ModelInstaller(
            self.storage,
            self.catalog,
            active_adapter=active_adapter,
            allowed_host_suffixes=allowed_host_suffixes,
        )
        self.active_adapter = active_adapter

    def list_catalog(self, *, category: str | None = None) -> list[CatalogEntry]:
        rows = self.catalog.list_entries()
        if category:
            rows = [e for e in rows if category in e.categories]
        return rows

    def list_installed(self) -> list[InstalledModel]:
        return self.installer.list_installed()

    def preview_install(self, model_id: str) -> InstallPreview:
        return self.installer.preview(model_id)

    def install(
        self,
        model_id: str,
        *,
        confirm_license: bool = False,
        confirm_install: bool = False,
    ) -> InstallJob:
        return self.installer.start_install(
            model_id, confirm_license=confirm_license, confirm_install=confirm_install
        )

    def install_user_file(self, **kwargs) -> InstalledModel:
        return self.installer.install_user_file(**kwargs)

    def uninstall(self, model_id: str, *, force: bool = False, loaded: list[str] | None = None) -> None:
        self.installer.uninstall(model_id, force=force, loaded=loaded)

    def storage_info(self) -> StorageInfo:
        return self.storage.info()

    def clear_cache(self) -> int:
        return self.storage.clear_cache()

    def relocate_storage(self, new_root: Path) -> Path:
        return self.storage.relocate(new_root)

    def update_catalog_from_file(self, path: Path) -> int:
        return self.catalog.replace_from_file(path)

    def update_catalog_from_url(self, url: str) -> int:
        return self.catalog.update_from_url(
            url, allowed_host_suffixes=self.installer.allowed_host_suffixes
        )
