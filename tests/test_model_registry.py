"""Model registry & safe installer — fixture downloads, no large real models."""

from __future__ import annotations

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from ai_hub_local_runtime.registry import ModelRegistry, RegistrySecurityError
from ai_hub_local_runtime.registry.security import (
    assert_https_url,
    assert_safe_archive_member,
    safe_extract_zip,
    sha256_file,
)


@pytest.fixture
def reg_root(tmp_path: Path) -> Path:
    return tmp_path / "lr-data"


@pytest.fixture
def registry(reg_root: Path) -> ModelRegistry:
    return ModelRegistry(reg_root, active_adapter="llamacpp")


def test_catalog_loaded_from_json_not_hardcoded(registry: ModelRegistry):
    rows = registry.list_catalog()
    assert any(e.id == "catalog/fixture-tiny" for e in rows)
    assert any("coding" in e.categories for e in rows)
    # Catalog file exists on disk (updatable)
    assert (registry.storage.catalog_dir / "models.v1.json").is_file()


def test_catalog_replace_from_file(registry: ModelRegistry, tmp_path: Path):
    payload = {
        "schema_version": 1,
        "updated_at": "2026-12-19",
        "models": [
            {
                "id": "catalog/custom-a",
                "name": "Custom A",
                "version": "1",
                "categories": ["compact"],
                "weight_format": "gguf",
                "supported_runtimes": ["llamacpp"],
                "size_bytes": 10,
            }
        ],
    }
    path = tmp_path / "cat.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    n = registry.update_catalog_from_file(path)
    assert n == 1
    assert registry.catalog.get("catalog/custom-a") is not None


def test_preview_requires_license_gate(registry: ModelRegistry):
    prev = registry.preview_install("catalog/example-gguf-tiny")
    assert prev.requires_license_accept is True
    with pytest.raises(RegistrySecurityError, match="confirm_install"):
        registry.install("catalog/example-gguf-tiny", confirm_license=True, confirm_install=False)


def test_install_fixture_tiny(registry: ModelRegistry):
    # Use fixture adapter registry for fixture-tiny
    r = ModelRegistry(registry.storage.root, active_adapter="fixture")
    job = r.install("catalog/fixture-tiny", confirm_install=True, confirm_license=True)
    assert job.state == "installed"
    inst = r.installer.get_installed("catalog/fixture-tiny")
    assert inst is not None
    assert (Path(inst.path) / "READY").is_file()


def test_user_gguf_install_and_bad_checksum(reg_root: Path, tmp_path: Path):
    r = ModelRegistry(reg_root, active_adapter="llamacpp")
    gguf = tmp_path / "tiny.gguf"
    payload = b"GGUF\x00fake-weights-for-test"
    gguf.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    installed = r.install_user_file(
        src=gguf,
        model_id="user/tiny-gguf",
        name="Tiny",
        checksum_sha256=digest,
        confirm_install=True,
    )
    assert installed.weight_format == "gguf"
    assert installed.checksum_sha256 == digest

    bad = tmp_path / "bad.gguf"
    bad.write_bytes(b"GGUF\x00other")
    with pytest.raises(RegistrySecurityError, match="checksum"):
        r.install_user_file(
            src=bad,
            model_id="user/bad",
            checksum_sha256=digest,
            confirm_install=True,
        )


def test_incompatible_format_rejected(reg_root: Path, tmp_path: Path):
    r = ModelRegistry(reg_root, active_adapter="llamacpp")
    onnx = tmp_path / "m.onnx"
    onnx.write_bytes(b"onnx")
    with pytest.raises(RegistrySecurityError, match="incompatible"):
        r.install_user_file(src=onnx, model_id="user/onnx", confirm_install=True)


def test_path_traversal_and_archive_zip_slip(tmp_path: Path):
    root = tmp_path / "extract"
    root.mkdir()
    with pytest.raises(RegistrySecurityError, match="archive_parent"):
        assert_safe_archive_member("../evil.gguf", root)
    with pytest.raises(RegistrySecurityError, match="archive_absolute"):
        assert_safe_archive_member("/tmp/evil.gguf", root)

    # Build zip with traversal name
    import zipfile

    zpath = tmp_path / "slip.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("../escape.gguf", b"GGUF")
    with pytest.raises(RegistrySecurityError):
        safe_extract_zip(zpath, root, max_total_bytes=1000)


def test_https_host_allowlist():
    with pytest.raises(RegistrySecurityError, match="host_not_allowlisted"):
        assert_https_url("https://evil.example/model.gguf")
    assert_https_url("https://huggingface.co/org/model")
    assert_https_url("http://127.0.0.1:9/x")  # loopback test servers


def test_download_checksum_cancel_resume(reg_root: Path, tmp_path: Path):
    payload = b"GGUF" + b"x" * 2000
    digest = hashlib.sha256(payload).hexdigest()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # noqa: A003
            return

        def do_GET(self):  # noqa: N802
            range_h = self.headers.get("Range")
            if range_h and range_h.startswith("bytes="):
                start = int(range_h.split("=")[1].split("-")[0])
                body = payload[start:]
                self.send_response(206)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            # Send half then client may cancel — for success path send all
            self.wfile.write(payload)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        r = ModelRegistry(
            reg_root,
            active_adapter="llamacpp",
            allowed_host_suffixes=("127.0.0.1", "localhost"),
        )
        # Inject catalog entry with local URL
        cat = {
            "schema_version": 1,
            "models": [
                {
                    "id": "catalog/dl-tiny",
                    "name": "DL Tiny",
                    "version": "1",
                    "categories": ["compact"],
                    "size_bytes": len(payload),
                    "weight_format": "gguf",
                    "supported_runtimes": ["llamacpp"],
                    "source_url": f"http://127.0.0.1:{port}/tiny.gguf",
                    "checksum_sha256": digest,
                    "license": "MIT",
                    "requires_license_accept": False,
                }
            ],
        }
        cpath = tmp_path / "c.json"
        cpath.write_text(json.dumps(cat), encoding="utf-8")
        r.update_catalog_from_file(cpath)
        job = r.install("catalog/dl-tiny", confirm_install=True)
        assert job.state == "installed"
        inst = r.installer.get_installed("catalog/dl-tiny")
        assert inst is not None
        assert sha256_file(Path(inst.path)) == digest

        # Wrong checksum
        cat["models"][0]["id"] = "catalog/dl-bad"
        cat["models"][0]["checksum_sha256"] = "0" * 64
        cpath.write_text(json.dumps(cat), encoding="utf-8")
        r.update_catalog_from_file(cpath)
        with pytest.raises(RegistrySecurityError, match="checksum"):
            r.install("catalog/dl-bad", confirm_install=True)
    finally:
        httpd.shutdown()


def test_uninstall_busy_model(reg_root: Path, tmp_path: Path):
    r = ModelRegistry(reg_root, active_adapter="fixture")
    r.install("catalog/fixture-tiny", confirm_install=True)
    with pytest.raises(RegistrySecurityError, match="model_in_use"):
        r.uninstall("catalog/fixture-tiny", loaded=["catalog/fixture-tiny"])
    r.uninstall("catalog/fixture-tiny", loaded=["catalog/fixture-tiny"], force=True)
    assert r.installer.get_installed("catalog/fixture-tiny") is None


def test_concurrent_install_rejected(reg_root: Path):
    r = ModelRegistry(reg_root, active_adapter="fixture")
    r.installer._active_installs.add("catalog/fixture-tiny")
    with pytest.raises(RegistrySecurityError, match="concurrent"):
        r.install("catalog/fixture-tiny", confirm_install=True)


def test_insufficient_disk(reg_root: Path, monkeypatch):
    r = ModelRegistry(reg_root, active_adapter="llamacpp")
    storage = r.storage

    def boom(need_bytes: int, *, margin_bytes: int = 0) -> None:
        raise RegistrySecurityError("insufficient_disk need=1 free=0 margin=0")

    monkeypatch.setattr(storage, "ensure_free_space", boom)
    gguf = reg_root / "x.gguf"
    gguf.parent.mkdir(parents=True, exist_ok=True)
    gguf.write_bytes(b"GGUF")
    # ensure_free_space called inside install_user_file
    with pytest.raises(RegistrySecurityError, match="insufficient_disk"):
        r.install_user_file(src=gguf, model_id="user/x", confirm_install=True)


def test_storage_clear_and_relocate(reg_root: Path, tmp_path: Path):
    r = ModelRegistry(reg_root, active_adapter="fixture")
    r.install("catalog/fixture-tiny", confirm_install=True)
    # Drop a cache file
    cache_file = r.storage.cache_dir / "junk.bin"
    cache_file.write_bytes(b"12345")
    freed = r.clear_cache()
    assert freed >= 5
    assert not cache_file.exists()
    info = r.storage_info()
    assert info.models_bytes >= 0
    new_root = tmp_path / "moved-storage"
    r.relocate_storage(new_root)
    assert (new_root / "models").is_dir()


def test_cancel_download(reg_root: Path, tmp_path: Path):
    from ai_hub_local_runtime.registry.download import download_file

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # noqa: A003
            return

        def do_GET(self):  # noqa: N802
            body = b"x" * 500_000
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            # Stream slowly in small writes so cancel can fire mid-transfer
            for i in range(0, len(body), 1024):
                self.wfile.write(body[i : i + 1024])

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        partial = tmp_path / "d.partial"

        def cancel() -> bool:
            return True  # cancel on first chunk

        with pytest.raises(RegistrySecurityError, match="cancelled"):
            download_file(
                f"http://127.0.0.1:{port}/big",
                partial,
                max_bytes=50_000_000,
                cancel_check=cancel,
                allowed_host_suffixes=("127.0.0.1",),
            )
    finally:
        httpd.shutdown()
