"""Unit tests for backup encryption/checksum (no Docker)."""

from __future__ import annotations

from pathlib import Path

import pytest
from ai_hub_core.backup_crypto import (
    BackupCryptoError,
    decrypt_file,
    encrypt_file,
    verify_checksum,
)
from cryptography.fernet import Fernet


def test_encrypt_decrypt_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("AIHUB_BACKUP_KEY", key)
    src = tmp_path / "dump.sql.gz"
    src.write_bytes(b"pg-dump-bytes-test")
    enc = tmp_path / "dump.sql.gz.enc"
    meta = encrypt_file(src, enc)
    assert verify_checksum(enc, meta["sha256_cipher"])
    out = tmp_path / "restored.sql.gz"
    dec = decrypt_file(enc, out, expect_plain_sha256=meta["sha256_plain"])
    assert out.read_bytes() == b"pg-dump-bytes-test"
    assert dec["sha256_plain"] == meta["sha256_plain"]


def test_tamper_detected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("AIHUB_BACKUP_KEY", key)
    src = tmp_path / "a.bin"
    src.write_bytes(b"abc")
    enc = tmp_path / "a.bin.enc"
    encrypt_file(src, enc)
    enc.write_bytes(enc.read_bytes() + b"x")
    with pytest.raises(BackupCryptoError):
        decrypt_file(enc, tmp_path / "out.bin")


def test_missing_key_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("AIHUB_BACKUP_KEY", raising=False)
    monkeypatch.delenv("AIHUB_BACKUP_PASSPHRASE", raising=False)
    with pytest.raises(BackupCryptoError):
        encrypt_file(tmp_path / "x", tmp_path / "y")
