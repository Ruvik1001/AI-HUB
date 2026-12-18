"""Backup artifact encryption helpers (Fernet) + checksum verification.

Encryption key: ``AIHUB_BACKUP_KEY`` (url-safe base64 32-byte key) or derive from
``AIHUB_BACKUP_PASSPHRASE`` via PBKDF2 (documented for ops; prefer random key).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path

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
    }
    dest.with_suffix(dest.suffix + ".meta.json").write_text(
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
