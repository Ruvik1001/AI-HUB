"""Backup encryption, manifests, retention prune (key never stored with ciphertext).

Encryption key: ``AIHUB_BACKUP_KEY`` (Fernet url-safe) or ``AIHUB_BACKUP_PASSPHRASE``
(+ optional ``AIHUB_BACKUP_SALT``). Prefer a random key kept in escrow **outside**
the backup directory.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


class BackupCryptoError(RuntimeError):
    pass


def _fernet_from_env() -> Fernet:
    key = (os.getenv("AIHUB_BACKUP_KEY") or "").strip()
    if key:
        return Fernet(key.encode("ascii") if isinstance(key, str) else key)
    phrase = (os.getenv("AIHUB_BACKUP_PASSPHRASE") or "").strip()
    if not phrase:
        raise BackupCryptoError(
            "Set AIHUB_BACKUP_KEY (Fernet) or AIHUB_BACKUP_PASSPHRASE for encrypted backups"
        )
    salt = (os.getenv("AIHUB_BACKUP_SALT") or "aihub-backup-v1").encode("utf-8")
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=390_000,
    )
    raw = base64.urlsafe_b64encode(kdf.derive(phrase.encode("utf-8")))
    return Fernet(raw)


def key_fingerprint_from_env() -> str | None:
    """Non-secret fingerprint for rotation tracking (SHA-256 of key material)."""
    key = (os.getenv("AIHUB_BACKUP_KEY") or "").strip()
    if key:
        return hashlib.sha256(key.encode("ascii")).hexdigest()[:16]
    phrase = (os.getenv("AIHUB_BACKUP_PASSPHRASE") or "").strip()
    if not phrase:
        return None
    salt = (os.getenv("AIHUB_BACKUP_SALT") or "aihub-backup-v1").encode("utf-8")
    return hashlib.sha256(phrase.encode("utf-8") + b"|" + salt).hexdigest()[:16]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def encrypt_file(src: Path, dest: Path) -> dict:
    f = _fernet_from_env()
    data = src.read_bytes()
    dest.write_bytes(f.encrypt(data))
    meta = {
        "source": src.name,
        "encrypted": dest.name,
        "sha256_plain": hashlib.sha256(data).hexdigest(),
        "sha256_cipher": sha256_file(dest),
        "alg": "fernet",
        "key_fingerprint": key_fingerprint_from_env(),
    }
    # Side meta next to ciphertext — never write the key itself
    dest.with_suffix(dest.suffix + ".crypto.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf-8"
    )
    return meta


def decrypt_file(src: Path, dest: Path, *, expect_plain_sha256: str | None = None) -> dict:
    f = _fernet_from_env()
    try:
        plain = f.decrypt(src.read_bytes())
    except InvalidToken as exc:
        raise BackupCryptoError("decrypt_failed_or_wrong_key") from exc
    dig = hashlib.sha256(plain).hexdigest()
    if expect_plain_sha256 and dig != expect_plain_sha256:
        raise BackupCryptoError("plain_checksum_mismatch")
    dest.write_bytes(plain)
    return {"sha256_plain": dig, "bytes": len(plain)}


def verify_checksum(path: Path, expected_sha256: str) -> bool:
    return sha256_file(path) == expected_sha256.lower()


def assert_key_not_in_backup_dir(backup_dir: Path) -> None:
    """Refuse if common key filenames sit beside dumps (ops mistake)."""
    banned = {
        "aihub_backup_key",
        "aihub_backup_key.pem",
        "backup.key",
        "fernet.key",
        ".aihub_backup_key",
        "update-private-key.pem",
        "secrets.env",
    }
    for p in backup_dir.iterdir() if backup_dir.is_dir() else []:
        if p.name.lower() in banned or p.name.endswith(".key"):
            raise BackupCryptoError(f"key_or_secret_colocated_with_backup:{p.name}")


def build_backup_manifest(
    *,
    file_name: str,
    sha256: str,
    hub_id: str,
    instance: str,
    encrypted: bool,
    retention_days: int,
    app_version: str,
    alembic_head: str | None = None,
    object_manifest: dict[str, Any] | None = None,
    consistency_note: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    body: dict[str, Any] = {
        "schema_version": 2,
        "file": file_name,
        "sha256": sha256,
        "created_at": now,
        "hub_id": hub_id,
        "instance": instance,
        "format": "pg_dump_sql_gz_fernet" if encrypted else "pg_dump_sql_gz",
        "encrypted": encrypted,
        "contains_secrets": False,
        "key_fingerprint": key_fingerprint_from_env() if encrypted else None,
        "retention_days": retention_days,
        "app_version_hint": app_version,
        "alembic_head": alembic_head,
        "object_storage": object_manifest or {"status": "not_included", "path": None},
        "consistency": {
            "strategy": "pg_dump_consistent_snapshot_plus_optional_object_manifest",
            "window_note": consistency_note
            or (
                "Postgres dump is transactionally consistent for the DB. "
                "Objects/files captured separately may include writes after dump start; "
                "prefer quiesce or accept RPO gap documented in DISASTER_RECOVERY.md."
            ),
        },
        "key_escrow": {
            "stored_with_backup": False,
            "procedure": "Keep AIHUB_BACKUP_KEY in offline/WORM escrow separate from backup media; "
            "record key_fingerprint in manifest for rotation matching.",
        },
    }
    if extra:
        body.update(extra)
    return body


@dataclass
class PruneResult:
    deleted: list[str]
    kept: list[str]
    protected_last: list[str]
    ok: bool
    error: str | None = None


_DUMP_RE = re.compile(r"^aihub-.+\.sql\.gz(\.enc)?$")


def list_backup_artifacts(backup_dir: Path) -> list[Path]:
    if not backup_dir.is_dir():
        return []
    return sorted(
        [p for p in backup_dir.iterdir() if p.is_file() and _DUMP_RE.match(p.name)],
        key=lambda p: p.stat().st_mtime,
    )


def prune_backups(
    backup_dir: Path,
    *,
    retention_days: int,
    protect_last_valid: int = 1,
    now: float | None = None,
) -> PruneResult:
    """Delete dumps older than retention_days but never the newest N valid copies.

    Validity = file exists and sibling ``*.meta.json`` with matching sha256 when present.
    """
    if retention_days < 0:
        return PruneResult([], [], [], ok=False, error="retention_days_negative")
    protect_last_valid = max(1, int(protect_last_valid))
    ts = now if now is not None else time.time()
    cutoff = ts - (retention_days * 86400)
    def _meta_for(dump: Path) -> Path:
        name = dump.name
        if name.endswith(".sql.gz.enc"):
            return dump.parent / f"{name[: -len('.sql.gz.enc')]}.meta.json"
        if name.endswith(".sql.gz"):
            return dump.parent / f"{name[: -len('.sql.gz')]}.meta.json"
        return dump.with_suffix(dump.suffix + ".meta.json")

    arts = list_backup_artifacts(backup_dir)
    valid: list[Path] = []
    for p in arts:
        meta = _meta_for(p)
        if meta.is_file():
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
                expected = str(data.get("sha256") or "")
                if expected and not verify_checksum(p, expected):
                    continue  # corrupt — do not count as protected valid
            except (OSError, json.JSONDecodeError):
                continue
        valid.append(p)

    # Newest first for protection
    valid_newest_first = sorted(valid, key=lambda p: p.stat().st_mtime, reverse=True)
    protected = {p.resolve() for p in valid_newest_first[:protect_last_valid]}
    deleted: list[str] = []
    kept: list[str] = []
    for p in arts:
        if p.resolve() in protected:
            kept.append(p.name)
            continue
        if p.stat().st_mtime >= cutoff:
            kept.append(p.name)
            continue
        meta = _meta_for(p)
        p.unlink(missing_ok=True)
        deleted.append(p.name)
        meta.unlink(missing_ok=True)
    return PruneResult(
        deleted=deleted,
        kept=kept,
        protected_last=[p.name for p in valid_newest_first[:protect_last_valid]],
        ok=True,
    )
