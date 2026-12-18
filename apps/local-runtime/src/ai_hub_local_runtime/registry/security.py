"""Install security — path traversal, symlink, archive, HTTPS source allowlist."""

from __future__ import annotations

import hashlib
import os
import tarfile
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse


class RegistrySecurityError(ValueError):
    pass


# Default: allow only HTTPS hosts we ship in catalog or localhost for tests.
DEFAULT_ALLOWED_HOST_SUFFIXES: tuple[str, ...] = (
    "huggingface.co",
    "hf.co",
    "github.com",
    "githubusercontent.com",
    "objects.githubusercontent.com",
    "ollama.com",
    "localhost",
    "127.0.0.1",
)


def assert_https_url(url: str, *, allowed_suffixes: tuple[str, ...] | None = None) -> None:
    parsed = urlparse(url)
    if parsed.scheme == "ollama":
        return  # handled by Ollama adapter API, not raw download
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}
    ):
        raise RegistrySecurityError(f"url_scheme_not_allowed:{parsed.scheme}")
    host = (parsed.hostname or "").lower()
    if not host:
        raise RegistrySecurityError("url_missing_host")
    suffixes = allowed_suffixes if allowed_suffixes is not None else DEFAULT_ALLOWED_HOST_SUFFIXES
    if host in {"127.0.0.1", "localhost"}:
        return
    if not any(host == s or host.endswith("." + s) for s in suffixes):
        raise RegistrySecurityError(f"url_host_not_allowlisted:{host}")


def safe_join(root: Path, *parts: str) -> Path:
    """Resolve path under root; reject traversal and escapes."""
    root_res = root.resolve()
    candidate = root_res.joinpath(*parts).resolve()
    try:
        candidate.relative_to(root_res)
    except ValueError as exc:
        raise RegistrySecurityError("path_traversal_rejected") from exc
    return candidate


def assert_no_symlink(path: Path) -> None:
    if path.is_symlink():
        raise RegistrySecurityError(f"symlink_rejected:{path}")


def assert_safe_archive_member(name: str, dest_root: Path) -> Path:
    """Reject absolute paths, .., and Windows drive escapes in archive members."""
    raw = name.replace("\\", "/")
    if raw.startswith("/") or raw.startswith("\\"):
        raise RegistrySecurityError(f"archive_absolute_path:{name}")
    pure = PurePosixPath(raw)
    if ".." in pure.parts:
        raise RegistrySecurityError(f"archive_parent_segment:{name}")
    if pure.is_absolute():
        raise RegistrySecurityError(f"archive_absolute_path:{name}")
    # Reject Windows drive-like "C:/..."
    if len(pure.parts) > 0 and len(pure.parts[0]) == 2 and pure.parts[0][1] == ":":
        raise RegistrySecurityError(f"archive_drive_path:{name}")
    target = safe_join(dest_root, *pure.parts)
    return target


def safe_extract_zip(archive: Path, dest: Path, *, max_total_bytes: int) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    total = 0
    with zipfile.ZipFile(archive, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            # Zip slip / symlink: ZipInfo may flag symlinks on some platforms
            if info.external_attr and (info.external_attr >> 16) & 0o120000 == 0o120000:
                raise RegistrySecurityError(f"archive_symlink_rejected:{info.filename}")
            target = assert_safe_archive_member(info.filename, dest)
            assert_no_symlink(target) if target.exists() else None
            total += int(info.file_size)
            if total > max_total_bytes:
                raise RegistrySecurityError("archive_too_large")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, open(target, "wb") as out:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
            assert_no_symlink(target)
            written.append(target)
    return written


def safe_extract_tar(archive: Path, dest: Path, *, max_total_bytes: int) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    total = 0
    with tarfile.open(archive, "r:*") as tf:
        for member in tf.getmembers():
            if member.issym() or member.islnk():
                raise RegistrySecurityError(f"archive_link_rejected:{member.name}")
            if not member.isfile():
                continue
            target = assert_safe_archive_member(member.name, dest)
            total += int(member.size)
            if total > max_total_bytes:
                raise RegistrySecurityError("archive_too_large")
            target.parent.mkdir(parents=True, exist_ok=True)
            src = tf.extractfile(member)
            if src is None:
                continue
            with src, open(target, "wb") as out:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
            assert_no_symlink(target)
            written.append(target)
    return written


def sha256_file(path: Path, *, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            data = f.read(chunk)
            if not data:
                break
            h.update(data)
    return h.hexdigest()


def verify_checksum(path: Path, expected_sha256: str) -> None:
    got = sha256_file(path)
    if got.lower() != expected_sha256.lower():
        raise RegistrySecurityError(f"checksum_mismatch expected={expected_sha256} got={got}")
