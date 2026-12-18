"""Model storage layout, disk accounting, relocate, cache cleanup."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from ai_hub_local_runtime.registry.security import (
    RegistrySecurityError,
    assert_no_symlink,
    safe_join,
)
from ai_hub_local_runtime.registry.types import StorageInfo


class ModelStorage:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.models_dir = root / "models"
        self.cache_dir = root / "cache" / "downloads"
        self.catalog_dir = root / "catalog"
        self.index_path = self.models_dir / "installed.json"
        self._ensure()

    def _ensure(self) -> None:
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.catalog_dir.mkdir(parents=True, exist_ok=True)

    def model_dir(self, model_id: str) -> Path:
        # Flatten id to safe directory name
        safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in model_id)
        if not safe or safe in {".", ".."}:
            raise RegistrySecurityError("invalid_model_id")
        return safe_join(self.models_dir, safe)

    def staging_dir(self, model_id: str) -> Path:
        return safe_join(self.cache_dir, f"staging_{''.join(ch if ch.isalnum() or ch in '-_.' else '_' for ch in model_id)}")

    def partial_path(self, model_id: str) -> Path:
        return self.staging_dir(model_id) / "download.partial"

    def dir_size(self, path: Path) -> int:
        if not path.exists():
            return 0
        total = 0
        for root, dirs, files in os.walk(path):
            # skip symlinked dirs
            dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]
            for name in files:
                fp = Path(root) / name
                if fp.is_symlink():
                    continue
                try:
                    total += fp.stat().st_size
                except OSError:
                    continue
        return total

    def info(self) -> StorageInfo:
        usage = shutil.disk_usage(str(self.root))
        return StorageInfo(
            models_dir=str(self.models_dir),
            cache_dir=str(self.cache_dir),
            models_bytes=self.dir_size(self.models_dir),
            cache_bytes=self.dir_size(self.cache_dir),
            free_bytes=int(usage.free),
            total_bytes=int(usage.total),
        )

    def ensure_free_space(self, need_bytes: int, *, margin_bytes: int = 64 * 1024 * 1024) -> None:
        free = shutil.disk_usage(str(self.root)).free
        if free < need_bytes + margin_bytes:
            raise RegistrySecurityError(
                f"insufficient_disk need={need_bytes} free={free} margin={margin_bytes}"
            )

    def clear_cache(self) -> int:
        """Remove download/staging cache; returns bytes freed (best-effort)."""
        before = self.dir_size(self.cache_dir)
        if self.cache_dir.exists():
            for child in list(self.cache_dir.iterdir()):
                try:
                    assert_no_symlink(child)
                    if child.is_dir():
                        shutil.rmtree(child)
                    else:
                        child.unlink(missing_ok=True)
                except (OSError, RegistrySecurityError):
                    continue
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        return max(0, before - self.dir_size(self.cache_dir))

    def load_index(self) -> dict:
        if not self.index_path.is_file():
            return {"schema_version": 1, "models": []}
        return json.loads(self.index_path.read_text(encoding="utf-8"))

    def save_index(self, data: dict) -> None:
        tmp = self.index_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.index_path)

    def relocate(self, new_root: Path) -> Path:
        """Move storage root to another disk/path atomically as possible."""
        new_root = new_root.expanduser().resolve()
        if new_root.exists() and any(new_root.iterdir()):
            raise RegistrySecurityError("relocate_target_not_empty")
        new_root.mkdir(parents=True, exist_ok=True)
        # Copy then swap — avoid cross-device rename failures mid-way where possible
        for name in ("models", "cache", "catalog"):
            src = self.root / name
            dst = new_root / name
            if src.exists():
                shutil.copytree(src, dst, dirs_exist_ok=True, symlinks=False)
        # Write marker
        (new_root / "STORAGE_ROOT").write_text(str(new_root), encoding="utf-8")
        self.root = new_root
        self.models_dir = new_root / "models"
        self.cache_dir = new_root / "cache" / "downloads"
        self.catalog_dir = new_root / "catalog"
        self.index_path = self.models_dir / "installed.json"
        return new_root
