"""Unit tests for backup encryption/checksum/retention (no Docker)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from ai_hub_core.backup_crypto import (
    BackupCryptoError,
    assert_key_not_in_backup_dir,
    build_backup_manifest,
    decrypt_file,
    encrypt_file,
    prune_backups,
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
    assert meta.get("key_fingerprint")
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


def test_refuse_colocated_key(tmp_path: Path):
    (tmp_path / "backup.key").write_text("nope", encoding="utf-8")
    with pytest.raises(BackupCryptoError, match="colocated"):
        assert_key_not_in_backup_dir(tmp_path)


def test_manifest_schema_v2():
    m = build_backup_manifest(
        file_name="x.sql.gz",
        sha256="abc",
        hub_id="hub1",
        instance="team",
        encrypted=False,
        retention_days=14,
        app_version="deadbeef",
        alembic_head="0009",
    )
    assert m["schema_version"] == 2
    assert m["hub_id"] == "hub1"
    assert m["key_escrow"]["stored_with_backup"] is False
    assert "consistency" in m


def test_prune_protects_last_valid(tmp_path: Path):
    now = time.time()
    # old dump + meta
    old = tmp_path / "aihub-team-old.sql.gz"
    old.write_bytes(b"old")
    old_meta = tmp_path / "aihub-team-old.meta.json"
    import hashlib

    sha_old = hashlib.sha256(b"old").hexdigest()
    old_meta.write_text(json.dumps({"sha256": sha_old}), encoding="utf-8")
    import os

    os.utime(old, (now - 20 * 86400, now - 20 * 86400))
    os.utime(old_meta, (now - 20 * 86400, now - 20 * 86400))

    new = tmp_path / "aihub-team-new.sql.gz"
    new.write_bytes(b"newdata")
    sha_new = hashlib.sha256(b"newdata").hexdigest()
    (tmp_path / "aihub-team-new.meta.json").write_text(
        json.dumps({"sha256": sha_new}), encoding="utf-8"
    )

    # Only one valid copy total after prune if retention 7 and protect 1 —
    # old is past retention; new is protected
    pr = prune_backups(tmp_path, retention_days=7, protect_last_valid=1, now=now)
    assert pr.ok
    assert "aihub-team-old.sql.gz" in pr.deleted
    assert new.exists()
    assert not old.exists()


def test_prune_never_deletes_sole_copy(tmp_path: Path):
    now = time.time()
    only = tmp_path / "aihub-team-only.sql.gz"
    only.write_bytes(b"solo")
    import hashlib
    import os

    sha = hashlib.sha256(b"solo").hexdigest()
    (tmp_path / "aihub-team-only.meta.json").write_text(json.dumps({"sha256": sha}), encoding="utf-8")
    os.utime(only, (now - 40 * 86400, now - 40 * 86400))
    pr = prune_backups(tmp_path, retention_days=14, protect_last_valid=1, now=now)
    assert only.exists()
    assert "aihub-team-only.sql.gz" in pr.protected_last
    assert "aihub-team-only.sql.gz" not in pr.deleted
