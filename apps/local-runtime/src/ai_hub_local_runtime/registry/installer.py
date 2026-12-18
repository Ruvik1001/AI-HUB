"""Atomic model install / uninstall with license confirmation gates."""

from __future__ import annotations

import logging
import shutil
import threading
import time
import uuid
from pathlib import Path

from ai_hub_local_runtime.registry.catalog import ModelCatalog
from ai_hub_local_runtime.registry.compatibility import (
    check_compatible,
    detect_format_from_path,
    runtimes_supporting_format,
)
from ai_hub_local_runtime.registry.download import copy_local_file, download_file
from ai_hub_local_runtime.registry.security import (
    RegistrySecurityError,
    assert_https_url,
    assert_no_symlink,
    safe_extract_tar,
    safe_extract_zip,
    sha256_file,
)
from ai_hub_local_runtime.registry.storage import ModelStorage
from ai_hub_local_runtime.registry.types import (
    CatalogEntry,
    InstalledModel,
    InstallJob,
    InstallPreview,
    InstallState,
)

log = logging.getLogger("ai_hub_local_runtime.registry.installer")


class ModelInstaller:
    def __init__(
        self,
        storage: ModelStorage,
        catalog: ModelCatalog,
        *,
        active_adapter: str,
        allowed_host_suffixes: tuple[str, ...] | None = None,
    ) -> None:
        self.storage = storage
        self.catalog = catalog
        self.active_adapter = active_adapter
        self.allowed_host_suffixes = allowed_host_suffixes
        self._jobs: dict[str, InstallJob] = {}
        self._lock = threading.Lock()
        self._active_installs: set[str] = set()

    def list_installed(self) -> list[InstalledModel]:
        raw = self.storage.load_index()
        return [InstalledModel.from_dict(m) for m in (raw.get("models") or [])]

    def get_installed(self, model_id: str) -> InstalledModel | None:
        for m in self.list_installed():
            if m.id == model_id:
                return m
        return None

    def preview(self, model_id: str) -> InstallPreview:
        entry = self.catalog.get(model_id)
        if entry is None:
            raise RegistrySecurityError(f"catalog_entry_not_found:{model_id}")
        ok, limitations = check_compatible(
            weight_format=entry.weight_format,
            supported_runtimes=entry.supported_runtimes,
            active_adapter=self.active_adapter,
        )
        info = self.storage.info()
        warnings: list[str] = []
        if entry.size_bytes and info.free_bytes < entry.size_bytes + 64 * 1024 * 1024:
            warnings.append("low_disk_for_install")
        if not entry.source_url and entry.weight_format != "remote_api":
            warnings.append("no_source_url_metadata_only")
            ok = False
            limitations = [*limitations, "missing_source_url"]
        if entry.id == "catalog/fixture-tiny":
            ok = True
            limitations = [lim for lim in limitations if "missing_source" not in lim]
            warnings = [w for w in warnings if w != "no_source_url_metadata_only"]
        return InstallPreview(
            entry_id=entry.id,
            name=entry.name,
            version=entry.version,
            download_bytes=entry.size_bytes,
            install_bytes=entry.size_bytes,
            free_disk_bytes=info.free_bytes,
            checksum_sha256=entry.checksum_sha256,
            license=entry.license,
            license_url=entry.license_url,
            requires_license_accept=entry.requires_license_accept,
            source_url=entry.source_url,
            compatible=ok,
            limitations=limitations,
            warnings=warnings,
        )

    def start_install(
        self,
        model_id: str,
        *,
        confirm_license: bool = False,
        confirm_install: bool = False,
    ) -> InstallJob:
        if not confirm_install:
            raise RegistrySecurityError("confirm_install_required")
        preview = self.preview(model_id)
        entry = self.catalog.get(model_id)
        assert entry is not None
        if entry.requires_license_accept and not confirm_license:
            raise RegistrySecurityError("license_accept_required")
        if not preview.compatible:
            raise RegistrySecurityError(f"incompatible:{','.join(preview.limitations)}")
        if self.get_installed(model_id):
            raise RegistrySecurityError("already_installed")

        with self._lock:
            if model_id in self._active_installs:
                raise RegistrySecurityError("concurrent_install_rejected")
            self._active_installs.add(model_id)

        job = InstallJob(
            job_id=str(uuid.uuid4()),
            model_id=model_id,
            state=InstallState.DOWNLOADING.value,
            bytes_total=entry.size_bytes,
        )
        self._jobs[job.job_id] = job

        try:
            if entry.id == "catalog/fixture-tiny" or (
                entry.weight_format == "remote_api" and not entry.source_url
            ):
                self._install_fixture_or_remote_meta(entry)
            elif entry.source_url and entry.source_url.startswith("ollama://"):
                raise RegistrySecurityError(
                    "ollama_pull_via_adapter_not_in_registry_installer; use Ollama adapter pull"
                )
            else:
                self._install_from_url(entry, job)
            job.state = InstallState.INSTALLED.value
        except Exception as exc:
            job.state = InstallState.FAILED.value
            job.error = str(exc)[:500]
            self._cleanup_partial(entry.id)
            raise
        finally:
            with self._lock:
                self._active_installs.discard(model_id)
        return job

    def cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job:
            return False
        job.cancel_requested = True
        return True

    def get_job(self, job_id: str) -> InstallJob | None:
        return self._jobs.get(job_id)

    def _cleanup_partial(self, model_id: str) -> None:
        staging = self.storage.staging_dir(model_id)
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        # Do not leave half-written model dir
        mdir = self.storage.model_dir(model_id)
        if mdir.exists() and not (mdir / "READY").is_file():
            shutil.rmtree(mdir, ignore_errors=True)

    def _install_fixture_or_remote_meta(self, entry: CatalogEntry) -> None:
        mdir = self.storage.model_dir(entry.id)
        if mdir.exists():
            shutil.rmtree(mdir)
        mdir.mkdir(parents=True, exist_ok=True)
        import json

        (mdir / "META.json").write_text(json.dumps(entry.to_dict(), indent=2), encoding="utf-8")
        (mdir / "READY").write_text("ok", encoding="utf-8")
        self._record(
            InstalledModel(
                id=entry.id,
                name=entry.name,
                version=entry.version,
                weight_format=entry.weight_format,
                path=str(mdir),
                size_bytes=0,
                checksum_sha256=None,
                license=entry.license,
                source="catalog",
                installed_at=time.time(),
                compatible_runtimes=list(entry.supported_runtimes),
                limitations=["remote_or_fixture_no_weights"],
            )
        )

    def _install_from_url(self, entry: CatalogEntry, job: InstallJob) -> None:
        url = entry.source_url
        if not url:
            raise RegistrySecurityError("missing_source_url")
        assert_https_url(url, allowed_suffixes=self.allowed_host_suffixes)
        self.storage.ensure_free_space(max(entry.size_bytes, 1))
        staging = self.storage.staging_dir(entry.id)
        staging.mkdir(parents=True, exist_ok=True)
        partial = self.storage.partial_path(entry.id)

        def progress(done: int, total: int) -> None:
            job.bytes_done = done
            job.bytes_total = total or job.bytes_total

        completed = download_file(
            url,
            partial,
            expected_sha256=entry.checksum_sha256,
            max_bytes=(entry.size_bytes * 2 + 1024 * 1024) if entry.size_bytes else 512 * 1024 * 1024,
            expected_size=entry.size_bytes or None,
            cancel_check=lambda: job.cancel_requested,
            progress=progress,
            allowed_host_suffixes=self.allowed_host_suffixes,
        )
        job.state = InstallState.VERIFYING.value
        mdir = self.storage.model_dir(entry.id)
        if mdir.exists():
            shutil.rmtree(mdir)
        mdir.mkdir(parents=True)

        # Archive vs raw weight
        name_lower = completed.name.lower()
        weight_path: Path
        max_extract = max(entry.size_bytes or 0, 1) + 64 * 1024 * 1024
        if name_lower.endswith(".zip"):
            files = safe_extract_zip(completed, mdir, max_total_bytes=max_extract)
            weight_path = _pick_weight(files, entry.weight_format)
        elif name_lower.endswith((".tar", ".tar.gz", ".tgz", ".tar.bz2")):
            files = safe_extract_tar(completed, mdir, max_total_bytes=max_extract)
            weight_path = _pick_weight(files, entry.weight_format)
        else:
            weight_path = mdir / completed.name
            shutil.copyfile(completed, weight_path)
            assert_no_symlink(weight_path)

        digest = sha256_file(weight_path)
        if entry.checksum_sha256 and digest.lower() != entry.checksum_sha256.lower():
            raise RegistrySecurityError("checksum_mismatch_after_extract")
        (mdir / "READY").write_text(digest, encoding="utf-8")
        self._record(
            InstalledModel(
                id=entry.id,
                name=entry.name,
                version=entry.version,
                weight_format=entry.weight_format,
                path=str(weight_path),
                size_bytes=weight_path.stat().st_size,
                checksum_sha256=digest,
                license=entry.license,
                source="catalog",
                installed_at=time.time(),
                compatible_runtimes=list(entry.supported_runtimes)
                or runtimes_supporting_format(entry.weight_format),
                limitations=[],
            )
        )
        shutil.rmtree(staging, ignore_errors=True)

    def install_user_file(
        self,
        src: Path,
        *,
        model_id: str,
        name: str | None = None,
        version: str = "0",
        license_name: str | None = None,
        checksum_sha256: str | None = None,
        confirm_install: bool = False,
        confirm_license: bool = False,
        license_requires_accept: bool = False,
    ) -> InstalledModel:
        if not confirm_install:
            raise RegistrySecurityError("confirm_install_required")
        if license_requires_accept and not confirm_license:
            raise RegistrySecurityError("license_accept_required")
        fmt = detect_format_from_path(str(src))
        ok, limitations = check_compatible(
            weight_format=fmt,
            supported_runtimes=runtimes_supporting_format(fmt),
            active_adapter=self.active_adapter,
        )
        if not ok:
            raise RegistrySecurityError(f"incompatible_user_format:{fmt}:{','.join(limitations)}")
        if self.get_installed(model_id):
            raise RegistrySecurityError("already_installed")
        self.storage.ensure_free_space(src.stat().st_size if src.is_file() else 1)
        mdir = self.storage.model_dir(model_id)
        if mdir.exists():
            shutil.rmtree(mdir)
        mdir.mkdir(parents=True)
        dest = mdir / src.name
        copy_local_file(src, dest, expected_sha256=checksum_sha256)
        digest = sha256_file(dest)
        (mdir / "READY").write_text(digest, encoding="utf-8")
        installed = InstalledModel(
            id=model_id,
            name=name or src.stem,
            version=version,
            weight_format=fmt,
            path=str(dest),
            size_bytes=dest.stat().st_size,
            checksum_sha256=digest,
            license=license_name,
            source="user_file",
            installed_at=time.time(),
            compatible_runtimes=runtimes_supporting_format(fmt),
            limitations=limitations,
        )
        self._record(installed)
        return installed

    def uninstall(self, model_id: str, *, force: bool = False, loaded: list[str] | None = None) -> None:
        loaded = loaded or []
        if model_id in loaded and not force:
            raise RegistrySecurityError("model_in_use_unload_first")
        inst = self.get_installed(model_id)
        if inst is None:
            raise RegistrySecurityError("not_installed")
        mdir = self.storage.model_dir(model_id)
        if mdir.exists():
            shutil.rmtree(mdir, ignore_errors=True)
        raw = self.storage.load_index()
        raw["models"] = [m for m in (raw.get("models") or []) if m.get("id") != model_id]
        self.storage.save_index(raw)
        self._cleanup_partial(model_id)

    def _record(self, model: InstalledModel) -> None:
        raw = self.storage.load_index()
        models = [m for m in (raw.get("models") or []) if m.get("id") != model.id]
        models.append(model.to_dict())
        raw["models"] = models
        raw["schema_version"] = 1
        self.storage.save_index(raw)


def _pick_weight(files: list[Path], weight_format: str) -> Path:
    fmt = weight_format.lower()
    for f in files:
        if fmt == "gguf" and f.suffix.lower() == ".gguf":
            return f
    if files:
        return files[0]
    raise RegistrySecurityError("archive_empty_no_weights")
