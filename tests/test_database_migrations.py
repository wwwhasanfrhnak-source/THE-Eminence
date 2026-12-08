import sqlite3

import pytest

from electrocalc.data import database


def test_windows_database_migration_is_repeatable_and_preserves_users(
    tmp_path, monkeypatch
):
    database_path = tmp_path / "legacy.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "CREATE TABLE users ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "username TEXT UNIQUE NOT NULL, "
            "password_hash TEXT NOT NULL, "
            "full_name TEXT, role TEXT NOT NULL DEFAULT 'engineer', "
            "phone TEXT, active INTEGER NOT NULL DEFAULT 1, "
            "created_at TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO users "
            "(username, password_hash, full_name, role, active, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("existing_user", "preserve-this-hash", "Existing User",
             "engineer", 1, "2024-01-01"),
        )

    monkeypatch.setattr(database, "DB_FILE", database_path)

    database.init_db()
    database.init_db()

    with sqlite3.connect(database_path) as connection:
        user = connection.execute(
            "SELECT username, password_hash, full_name FROM users"
        ).fetchone()
        version = connection.execute("PRAGMA user_version").fetchone()[0]

    assert user == (
        "existing_user", "preserve-this-hash", "Existing User"
    )
    assert version == database.DATABASE_SCHEMA_VERSION


def test_windows_database_refuses_a_newer_schema_without_modifying_it(
    tmp_path, monkeypatch
):
    database_path = tmp_path / "future.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE sentinel (value TEXT)")
        connection.execute(
            "PRAGMA user_version = {}".format(
                database.DATABASE_SCHEMA_VERSION + 1
            )
        )

    monkeypatch.setattr(database, "DB_FILE", database_path)

    with pytest.raises(RuntimeError, match="جدیدتر"):
        database.init_db()

    with sqlite3.connect(database_path) as connection:
        tables = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%'"
            )
        }
        version = connection.execute("PRAGMA user_version").fetchone()[0]

    assert tables == {"sentinel"}
    assert version == database.DATABASE_SCHEMA_VERSION + 1
