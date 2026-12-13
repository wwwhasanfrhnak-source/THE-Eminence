"""تست انتقال حساب کاربری (export/import رمزنگاری‌شده)."""

import uuid

import pytest

from electrocalc.auth import users
from electrocalc.core import account_transfer
from conftest import TEST_ISSUER_PASSPHRASE
from electrocalc.data.database import get_connection


def _make_user(username):
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO users
                (username, password_hash, full_name, role, active,
                 account_status, platform_windows, platform_android,
                 is_superadmin, permissions_version, created_at, updated_at)
            VALUES (?, ?, 'Transfer User', 'engineer', 1, 'active',
                    1, 0, 0, 1, '2026-01-01', '2026-01-01')
            """,
            (username, users.hash_password("transfer-pass-123")),
        )
        conn.execute(
            "INSERT INTO user_permissions "
            "(username, permission_key, allowed, granted_at) "
            "VALUES (?, 'tasks.view', 1, '2026-01-01')",
            (username,),
        )
        conn.commit()
    finally:
        conn.close()


def test_export_import_roundtrip(tmp_path):
    username = "transfer_" + uuid.uuid4().hex[:10]
    _make_user(username)
    path = tmp_path / "account.bin"

    account_transfer.export_account(username, "strong-pass-1", str(path),
        issuer_passphrase=TEST_ISSUER_PASSPHRASE)
    assert path.exists() and path.stat().st_size > 0

    # کاربر را حذف کن تا ورود واقعاً بازیابی شود
    conn = get_connection()
    try:
        conn.execute("DELETE FROM users WHERE username = ?", (username,))
        conn.execute(
            "DELETE FROM user_permissions WHERE username = ?", (username,))
        conn.commit()
    finally:
        conn.close()
    assert users.get_user(username) is None

    imported = account_transfer.import_account(str(path), "strong-pass-1")
    assert imported == username

    restored = users.get_user(username)
    assert restored is not None
    assert restored["role"] == "engineer"
    assert users.verify_password(restored["password_hash"], "transfer-pass-123")

    conn = get_connection()
    try:
        perms = conn.execute(
            "SELECT permission_key FROM user_permissions WHERE username = ?",
            (username,),
        ).fetchall()
    finally:
        conn.close()
    assert [p[0] for p in perms] == ["tasks.view"]


def test_import_wrong_passphrase_fails(tmp_path):
    username = "transfer_bad_" + uuid.uuid4().hex[:8]
    _make_user(username)
    path = tmp_path / "account.bin"
    account_transfer.export_account(username, "right-pass", str(path),
        issuer_passphrase=TEST_ISSUER_PASSPHRASE)

    with pytest.raises(ValueError, match="گذرواژه"):
        account_transfer.import_account(str(path), "wrong-pass")


def test_import_corrupt_file_fails(tmp_path):
    path = tmp_path / "corrupt.bin"
    path.write_bytes(b"not-a-valid-encrypted-blob")
    with pytest.raises(ValueError):
        account_transfer.import_account(str(path), "any-pass")


def test_export_unknown_user_fails(tmp_path):
    with pytest.raises(ValueError, match="کاربر یافت نشد"):
        account_transfer.export_account(
            "no_such_user_" + uuid.uuid4().hex[:6],
            "strong-pass",
            str(tmp_path / "x.bin"),
            issuer_passphrase=TEST_ISSUER_PASSPHRASE,
        )


def test_import_rejects_malformed_payload(tmp_path):
    """فایل رمزشده با payload نامعتبر باید خطا بدهد و چیزی ننویسد."""
    username = "transfer_mal_" + uuid.uuid4().hex[:8]
    _make_user(username)
    path = tmp_path / "bad.bin"
    # payload بدون فیلد user — رمزنگاری معتبر ولی داده نامعتبر
    blob = account_transfer.encrypt_bytes(b'{"foo": 1}', "pass-123")
    path.write_bytes(blob)
    with pytest.raises(ValueError):
        account_transfer.import_account(str(path), "pass-123")
    assert users.get_user(username) is not None
