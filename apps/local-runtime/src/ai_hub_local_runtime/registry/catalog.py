"""Updatable model catalog — JSON on disk, not hardcoded name lists in Python."""

from __future__ import annotations

import json
import logging
import shutil
from importlib import resources
from pathlib import Path
from typing import Any

import httpx

from ai_hub_local_runtime.registry.security import RegistrySecurityError, assert_https_url
from ai_hub_local_runtime.registry.types import CatalogEntry

log = logging.getLogger("ai_hub_local_runtime.registry.catalog")

CATALOG_FILENAME = "models.v1.json"


def bundled_catalog_path() -> Path | None:
    """Locate seed catalog shipped with the package or repo data/ folder."""
    # 1) Package data (if force-included)
    try:
        root = resources.files("ai_hub_local_runtime")
        candidate = root.joinpath("data", "catalog", CATALOG_FILENAME)
        if candidate.is_file():
            return Path(str(candidate))
    except (TypeError, AttributeError, FileNotFoundError):
        pass
    # 2) Source-tree relative (dev / editable install)
    here = Path(__file__).resolve()
    for parent in here.parents:
        cand = parent / "data" / "catalog" / CATALOG_FILENAME
        if cand.is_file():
            return cand
        # apps/local-runtime/data/...
        cand2 = parent / "apps" / "local-runtime" / "data" / "catalog" / CATALOG_FILENAME
        if cand2.is_file():
            return cand2
    return None


class ModelCatalog:
    def __init__(self, catalog_dir: Path) -> None:
        self.catalog_dir = catalog_dir
        self.catalog_dir.mkdir(parents=True, exist_ok=True)
        self.active_path = self.catalog_dir / CATALOG_FILENAME
        self._ensure_seed()

    def _ensure_seed(self) -> None:
        if self.active_path.is_file():
            return
        seed = bundled_catalog_path()
        if seed is None:
            # Minimal empty catalog — still valid schema
            self.active_path.write_text(
                json.dumps({"schema_version": 1, "updated_at": None, "models": []}, indent=2),
                encoding="utf-8",
            )
            return
        shutil.copyfile(seed, self.active_path)

    def load_raw(self) -> dict[str, Any]:
        data = json.loads(self.active_path.read_text(encoding="utf-8"))
        if int(data.get("schema_version") or 0) != 1:
            raise RegistrySecurityError(f"unsupported_catalog_schema:{data.get('schema_version')}")
        return data

    def list_entries(self) -> list[CatalogEntry]:
        raw = self.load_raw()
        return [CatalogEntry.from_dict(m) for m in (raw.get("models") or []) if isinstance(m, dict)]

    def get(self, model_id: str) -> CatalogEntry | None:
        for e in self.list_entries():
            if e.id == model_id:
                return e
        return None

    def replace_from_file(self, path: Path) -> int:
        """Validate and atomically replace local catalog JSON."""
        data = json.loads(path.read_text(encoding="utf-8"))
        if int(data.get("schema_version") or 0) != 1:
            raise RegistrySecurityError("unsupported_catalog_schema")
        models = data.get("models")
        if not isinstance(models, list):
            raise RegistrySecurityError("catalog_models_not_list")
        # Validate each entry parses
        for m in models:
            if not isinstance(m, dict) or not m.get("id"):
                raise RegistrySecurityError("catalog_entry_invalid")
            CatalogEntry.from_dict(m)
        tmp = self.active_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(self.active_path)
        return len(models)

    def update_from_url(
        self,
        url: str,
        *,
        allowed_host_suffixes: tuple[str, ...] | None = None,
    ) -> int:
        """Fetch catalog over HTTPS from allowlisted host and replace."""
        assert_https_url(url, allowed_suffixes=allowed_host_suffixes)
        with httpx.Client(timeout=60.0, trust_env=False, follow_redirects=True) as client:
            r = client.get(url)
            if r.status_code >= 400:
                raise RegistrySecurityError(f"catalog_fetch_http_{r.status_code}")
            data = r.json()
        tmp = self.catalog_dir / "download_catalog.tmp.json"
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        try:
            return self.replace_from_file(tmp)
        finally:
            tmp.unlink(missing_ok=True)
