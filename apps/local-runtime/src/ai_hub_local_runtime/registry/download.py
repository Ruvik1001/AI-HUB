"""HTTPS download with resume, cancel, size cap, checksum — no shell scripts."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

import httpx

from ai_hub_local_runtime.registry.security import (
    RegistrySecurityError,
    assert_https_url,
    sha256_file,
    verify_checksum,
)

log = logging.getLogger("ai_hub_local_runtime.registry.download")

CancelCheck = Callable[[], bool]
ProgressCb = Callable[[int, int], None]


def download_file(
    url: str,
    dest_partial: Path,
    *,
    expected_sha256: str | None = None,
    max_bytes: int | None = None,
    expected_size: int | None = None,
    cancel_check: CancelCheck | None = None,
    progress: ProgressCb | None = None,
    allowed_host_suffixes: tuple[str, ...] | None = None,
) -> Path:
    """Download to ``dest_partial`` (resumable). Returns final path after rename to ``.complete``."""
    assert_https_url(url, allowed_suffixes=allowed_host_suffixes)
    dest_partial.parent.mkdir(parents=True, exist_ok=True)
    existing = dest_partial.stat().st_size if dest_partial.is_file() else 0
    headers: dict[str, str] = {}
    if existing > 0:
        headers["Range"] = f"bytes={existing}-"

    final = dest_partial.with_suffix(dest_partial.suffix + ".complete")
    mode = "ab" if existing > 0 else "wb"

    try:
        with httpx.Client(timeout=120.0, trust_env=False, follow_redirects=True) as client:
            with client.stream("GET", url, headers=headers) as resp:
                if resp.status_code in {200, 206}:
                    pass
                elif resp.status_code == 416 and existing > 0:
                    pass
                else:
                    raise RegistrySecurityError(f"download_http_{resp.status_code}")

                total = existing
                cl = resp.headers.get("content-length")
                if cl and cl.isdigit():
                    total = existing + int(cl)
                if expected_size is not None:
                    total = expected_size
                if max_bytes is not None and total > max_bytes:
                    raise RegistrySecurityError(f"download_exceeds_max_bytes:{total}>{max_bytes}")

                done = existing
                if resp.status_code != 416:
                    with open(dest_partial, mode) as out:
                        for chunk in resp.iter_bytes(1024 * 64):
                            if cancel_check and cancel_check():
                                raise RegistrySecurityError("download_cancelled")
                            done += len(chunk)
                            if max_bytes is not None and done > max_bytes:
                                raise RegistrySecurityError("download_exceeds_max_bytes")
                            out.write(chunk)
                            if progress:
                                progress(done, total or done)
    except RegistrySecurityError:
        raise
    except httpx.HTTPError as exc:
        raise RegistrySecurityError(f"download_transport:{exc}") from exc

    if expected_size is not None and dest_partial.stat().st_size != expected_size:
        # Allow if server didn't support size exactly but checksum will decide
        if expected_sha256 is None:
            raise RegistrySecurityError(
                f"size_mismatch got={dest_partial.stat().st_size} expected={expected_size}"
            )

    if expected_sha256:
        verify_checksum(dest_partial, expected_sha256)

    # Atomic finalize
    if final.exists():
        final.unlink()
    dest_partial.replace(final)
    return final


def copy_local_file(src: Path, dest: Path, *, expected_sha256: str | None = None) -> Path:
    src = src.expanduser().resolve()
    if not src.is_file():
        raise RegistrySecurityError(f"local_file_missing:{src}")
    if src.is_symlink():
        raise RegistrySecurityError("local_symlink_rejected")
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = src.read_bytes()
    dest.write_bytes(data)
    if expected_sha256:
        verify_checksum(dest, expected_sha256)
    return dest
