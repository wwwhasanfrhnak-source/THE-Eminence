import importlib.util
import sqlite3
import sys
from pathlib import Path

import pytest


DATABASE_MODULE = Path(__file__).resolve().parents[1] / "database.py"
MOBILE_APP_DIR = str(DATABASE_MODULE.parent)
if MOBILE_APP_DIR not in sys.path:
    sys.path.insert(0, MOBILE_APP_DIR)
SPEC = importlib.util.spec_from_file_location(
    "mobile_database_permissions_under_test", DATABASE_MODULE
)
mobile_database = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mobile_database)


def _initialize(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(
        mobile_database, "get_database_path", lambda: database_path
    )
    mobile_database.initialize_database()
    return database_path


def test_new_engineer_gets_explicit_limited_role_grants(tmp_path, monkeypatch):
    _initialize(tmp_path, monkeypatch)

    user_id = mobile_database.create_user(
        "worker_one", "secure-password", role="engineer"
    )
    with sqlite3.connect(str(mobile_database.get_database_path())) as connection:
        connection.row_factory = sqlite3.Row
        user = connection.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()

    assert mobile_database.list_user_permissions("worker_one")
    assert "projects.view" in mobile_database.list_user_permissions("worker_one")
    assert user["is_superadmin"] == 0


def test_permission_grants_are_transactional_and_cannot_exceed_actor(
    tmp_path, monkeypatch
):
    _initialize(tmp_path, monkeypatch)
    mobile_database.create_user(
        "admin", "secure-password", role="admin", is_superadmin=1
    )
    mobile_database.create_user("worker_one", "secure-password")
    mobile_database.create_user("worker_two", "secure-password")
    previous_permissions = mobile_database.list_user_permissions("worker_two")

    with pytest.raises(PermissionError):
        mobile_database.set_user_permissions(
            "worker_two", ["users.permissions"], "worker_one"
        )

    assert (
        mobile_database.list_user_permissions("worker_two")
        == previous_permissions
    )
    mobile_database.set_user_permissions(
        "worker_two", ["projects.view"], "admin"
    )
    assert mobile_database.list_user_permissions("worker_two") == [
        "projects.view"
    ]
