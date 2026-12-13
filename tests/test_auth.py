"""تست هش رمز، مهاجرت از SHA-256 و مجوزها."""

import hashlib
import secrets

import pytest

from electrocalc.auth import permissions, users


def _legacy_pbkdf2_hash(password, rounds=1000):
    """هش با همان قالب نسخه قدیمی برنامه (pbkdf2_sha256$rounds$salt$digest)."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, rounds)
    return f"pbkdf2_sha256${rounds}${salt.hex()}${digest.hex()}"


def test_bcrypt_hash_roundtrip():
    stored = users.hash_password("secret123")
    assert stored.startswith(("$2a$", "$2b$", "$2y$"))
    assert users.verify_password(stored, "secret123")
    assert not users.verify_password(stored, "wrong")
    assert not users.needs_rehash(stored)


def test_first_admin_bootstrap_is_secure_and_one_time(tmp_path, monkeypatch):
    from electrocalc.data import database

    database_path = tmp_path / "first-admin.db"
    monkeypatch.setattr(database, "DB_FILE", database_path)
    database.init_db()

    with database.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0

    user_id = users.create_first_admin(
        "first_admin", "a-strong-password", "First Admin"
    )
    with database.connection() as conn:
        user = conn.execute(
            "SELECT username, password_hash, role, is_superadmin "
            "FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        assert conn.execute(
            "SELECT COUNT(*) FROM audit_log "
            "WHERE action = 'first_admin_created'"
        ).fetchone()[0] == 1

    assert user["username"] == "first_admin"
    assert user["role"] == "admin"
    assert user["is_superadmin"] == 1
    assert users.verify_password(user["password_hash"], "a-strong-password")
    with pytest.raises(PermissionError):
        users.create_first_admin("second_admin", "another-strong-password")


def test_legacy_sha256_is_verified_and_flagged():
    legacy = hashlib.sha256("oldpass".encode()).hexdigest()
    assert users.verify_password(legacy, "oldpass")
    assert not users.verify_password(legacy, "nope")
    assert users.needs_rehash(legacy)


def test_legacy_pbkdf2_sha256_is_verified_and_flagged():
    stored = _legacy_pbkdf2_hash("oldpass456")
    assert users.verify_password(stored, "oldpass456")
    assert not users.verify_password(stored, "wrong")
    assert users.needs_rehash(stored)


def test_legacy_pbkdf2_malformed_and_runaway_rounds_rejected():
    assert not users.verify_password("pbkdf2_sha256$bad", "x")
    assert not users.verify_password("pbkdf2_sha256$abc$$$", "x")
    huge = _legacy_pbkdf2_hash("x", rounds=1)
    runaway = huge.replace("$1$", f"${users._PBKDF2_MAX_ROUNDS + 1}$", 1)
    assert not users.verify_password(runaway, "x")


def test_login_migrates_pbkdf2_hash_to_bcrypt():
    username = "pbkdf2_legacy_user"
    stored = _legacy_pbkdf2_hash("pbkdf2pass")

    from electrocalc.data.database import get_connection
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO users "
        "(username, password_hash, full_name, role, active, created_at) "
        "VALUES (?, ?, '', 'engineer', 1, '2024-01-01')",
        (username, stored),
    )
    conn.commit()
    conn.close()

    assert users.login(username, "badpass") is None
    user = users.login(username, "pbkdf2pass")
    assert user is not None

    upgraded = users.get_user(username)["password_hash"]
    assert upgraded.startswith(("$2a$", "$2b$", "$2y$"))
    assert users.verify_password(upgraded, "pbkdf2pass")


def test_login_migrates_legacy_hash_to_bcrypt():
    username = "legacy_test_user"
    legacy = hashlib.sha256("legacy123".encode()).hexdigest()

    from electrocalc.data.database import get_connection
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO users "
        "(username, password_hash, full_name, role, active, created_at) "
        "VALUES (?, ?, '', 'engineer', 1, '2024-01-01')",
        (username, legacy),
    )
    conn.commit()
    conn.close()

    assert users.login(username, "badpass") is None
    user = users.login(username, "legacy123")
    assert user is not None

    upgraded = users.get_user(username)["password_hash"]
    assert upgraded.startswith(("$2a$", "$2b$", "$2y$"))
    assert users.verify_password(upgraded, "legacy123")


def test_create_user_validation():
    with pytest.raises(ValueError):
        users.create_user("  ", "secret123")
    with pytest.raises(ValueError):
        users.create_user("shortpass_user", "123")


def test_permissions_defaults_and_overrides():
    assert permissions.has_permission(
        {"role": "admin", "is_superadmin": 1}, "manage_users"
    )
    assert permissions.has_permission({"role": "engineer"}, "create_report")
    assert not permissions.has_permission({"role": "engineer"}, "export_data")
    assert not permissions.has_permission({"role": "viewer"}, "create_project")

    engineer = {"role": "engineer", "permissions": "export_data,create_report"}
    assert permissions.has_permission(engineer, "export_data")
    assert not permissions.has_permission(engineer, "manage_users")
    assert not permissions.has_permission(None, "export_data")
