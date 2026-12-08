import importlib.util
import sqlite3
import sys
from pathlib import Path


DATABASE_MODULE = Path(__file__).resolve().parents[1] / "database.py"
MOBILE_APP_DIR = str(DATABASE_MODULE.parent)
if MOBILE_APP_DIR not in sys.path:
    sys.path.insert(0, MOBILE_APP_DIR)
SPEC = importlib.util.spec_from_file_location(
    "mobile_database_under_test", DATABASE_MODULE
)
mobile_database = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mobile_database)
AUTH_SPEC = importlib.util.spec_from_file_location(
    "mobile_auth_under_test", DATABASE_MODULE.parent / "auth.py"
)
mobile_auth = importlib.util.module_from_spec(AUTH_SPEC)
AUTH_SPEC.loader.exec_module(mobile_auth)


def test_initialize_migrates_legacy_schema_without_losing_users(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    with sqlite3.connect(str(database_path)) as connection:
        connection.execute(
            "CREATE TABLE users ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "username TEXT UNIQUE NOT NULL, "
            "password_hash TEXT NOT NULL, "
            "created_at TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO users (username, password_hash, created_at) "
            "VALUES (?, ?, ?)",
            ("existing_user", "preserve-this-hash", "2024-01-01"),
        )
        connection.execute(
            "CREATE TABLE projects ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO projects (name) VALUES (?)",
            ("Existing project",),
        )

    monkeypatch.setattr(
        mobile_database, "get_database_path", lambda: database_path
    )

    mobile_database.initialize_database()
    mobile_database.initialize_database()

    with sqlite3.connect(str(database_path)) as connection:
        connection.row_factory = sqlite3.Row
        user = connection.execute(
            "SELECT username, password_hash, active, role FROM users"
        ).fetchone()
        project = connection.execute(
            "SELECT name, status FROM projects"
        ).fetchone()
        version = connection.execute("PRAGMA user_version").fetchone()[0]

    assert user["username"] == "existing_user"
    assert user["password_hash"] == "preserve-this-hash"
    assert user["active"] == 1
    assert user["role"] == "engineer"
    assert project["name"] == "Existing project"
    assert project["status"] == "in_progress"
    assert version == mobile_database.DATABASE_SCHEMA_VERSION


def test_initialize_refuses_a_newer_database_schema(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    with sqlite3.connect(str(database_path)) as connection:
        connection.execute(
            "CREATE TABLE users ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "username TEXT UNIQUE NOT NULL, "
            "password_hash TEXT NOT NULL, "
            "created_at TEXT NOT NULL)"
        )
        connection.execute(
            "PRAGMA user_version = {}".format(
                mobile_database.DATABASE_SCHEMA_VERSION + 1
            )
        )

    monkeypatch.setattr(
        mobile_database, "get_database_path", lambda: database_path
    )

    try:
        mobile_database.initialize_database()
    except RuntimeError as exc:
        assert "جدیدتر" in str(exc)
    else:
        raise AssertionError("A newer database schema must not be downgraded.")

    with sqlite3.connect(str(database_path)) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
            if not row[0].startswith("sqlite_")
        }
    assert tables == {"users"}


def test_fresh_database_allows_explicit_first_admin_bootstrap(
    tmp_path, monkeypatch
):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(
        mobile_database, "get_database_path", lambda: database_path
    )
    monkeypatch.setattr(
        mobile_auth, "get_connection", mobile_database.get_connection
    )

    mobile_database.initialize_database()
    with sqlite3.connect(str(database_path)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0

    user, _permissions, error = mobile_auth.bootstrap_local_admin(
        "first_admin", "a-strong-password"
    )

    assert error == ""
    assert user["username"] == "first_admin"
    assert user["is_superadmin"] == 1
