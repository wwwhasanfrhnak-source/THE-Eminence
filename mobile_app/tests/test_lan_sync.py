import importlib.util
import sys
from contextlib import closing
from pathlib import Path

import pytest


MOBILE_APP_DIR = str(Path(__file__).resolve().parents[1])
if MOBILE_APP_DIR not in sys.path:
    sys.path.insert(0, MOBILE_APP_DIR)
import api
import database

SYNC_MODULE = Path(MOBILE_APP_DIR) / "core" / "lan_sync.py"
SPEC = importlib.util.spec_from_file_location(
    "mobile_lan_sync_under_test", SYNC_MODULE
)
mobile_sync = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mobile_sync)


def _initialize(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(database, "get_database_path", lambda: database_path)
    database.initialize_database()
    return database_path


def test_sync_exchanges_only_permitted_rows_and_stores_watermark(
    tmp_path, monkeypatch
):
    _initialize(tmp_path, monkeypatch)
    local_project_id = database.create_project(
        "Local", created_by="worker"
    )
    remote_timestamp = "2024-01-02T03:04:05.000000+00:00"
    remote_delta = {
        "generated_at": "2025-01-02T03:04:05.000000+00:00",
        "tables": {
            "projects": [
                {
                    "id": 700,
                    "name": "Remote",
                    "created_by": "worker",
                    "created_at": remote_timestamp,
                    "updated_at": remote_timestamp,
                }
            ],
            "reports": [],
            "timesheets": [],
        },
    }
    calls = {}

    def fake_delta(server, token, since):
        calls["delta"] = (server, token, since)
        return remote_delta

    def fake_merge(server, token, payload):
        calls["merge"] = (server, token, payload)
        return {"merged": 1}

    monkeypatch.setattr(api, "delta", fake_delta)
    monkeypatch.setattr(api, "merge", fake_merge)
    server_url = "https://192.168.1.20:8443"
    result = mobile_sync.sync_with_lan_server(
        server_url,
        "token",
        "worker",
        {"sync.manage", "projects.view"},
    )

    assert calls["delta"] == (
        server_url,
        "token",
        "",
    )
    local_rows = calls["merge"][2]["tables"]["projects"]
    assert [row["id"] for row in local_rows] == [local_project_id]
    assert calls["merge"][2]["tables"]["reports"] == []
    assert result["sent"] == 1
    assert result["received"] == 1
    assert database.list_projects()[0]["name"] == "Remote"

    with closing(database.get_connection()) as connection:
        watermark = connection.execute(
            "SELECT value FROM app_settings WHERE key = ?",
            (mobile_sync._sync_key(server_url),),
        ).fetchone()["value"]
    assert watermark == result["last_sync"]


def test_sync_watermark_does_not_skip_changes_after_snapshot(
    tmp_path, monkeypatch
):
    _initialize(tmp_path, monkeypatch)
    remote_delta = {
        "generated_at": "2025-01-02T03:04:05.000000+00:00",
        "tables": {"projects": [], "reports": [], "timesheets": []},
    }
    late_project = {}

    monkeypatch.setattr(api, "delta", lambda *_args: remote_delta)

    def merge_after_local_snapshot(_server, _token, _payload):
        late_project["id"] = database.create_project(
            "Created during sync", created_by="worker"
        )
        return {"merged": 0}

    monkeypatch.setattr(api, "merge", merge_after_local_snapshot)
    result = mobile_sync.sync_with_lan_server(
        "https://192.168.1.20:8443",
        "token",
        "worker",
        {"sync.manage", "projects.view"},
    )

    next_delta = mobile_sync._local_delta(
        result["last_sync"], "worker", {"projects.view"}
    )
    assert [
        row["id"] for row in next_delta["tables"]["projects"]
    ] == [late_project["id"]]


def test_sync_snapshot_watermark_rejects_invalid_timestamps():
    with pytest.raises(ValueError, match="timezone"):
        mobile_sync._sync_snapshot_watermark(
            {"generated_at": "2025-01-02T03:04:05"},
            {"generated_at": "2025-01-02T03:04:06+00:00"},
        )


def test_sync_requires_management_permission_before_network_access(
    monkeypatch,
):
    def unexpected_call(*_args, **_kwargs):
        pytest.fail("Network sync must not start without its grant.")

    monkeypatch.setattr(api, "delta", unexpected_call)
    with pytest.raises(PermissionError):
        mobile_sync.sync_with_lan_server(
            "https://192.168.1.20:8443",
            "token",
            "worker",
            {"projects.view"},
        )


def test_sync_merge_is_atomic_and_ignores_non_allowlisted_tables(
    tmp_path, monkeypatch
):
    _initialize(tmp_path, monkeypatch)
    payload = {
        "tables": {
            "projects": [
                {
                    "id": 900,
                    "name": "Valid row",
                    "created_at": "2024-01-02T03:04:05+00:00",
                    "updated_at": "2024-01-02T03:04:05+00:00",
                }
            ],
            "users": [{"id": 1, "username": "should-not-merge"}],
            "reports": [{"id": 2}],
        }
    }

    with pytest.raises(ValueError):
        database.merge_sync_delta(payload)

    with closing(database.get_connection()) as connection:
        project_count = connection.execute(
            "SELECT COUNT(*) FROM projects WHERE id = 900"
        ).fetchone()[0]
        user_count = connection.execute(
            "SELECT COUNT(*) FROM users WHERE username = 'should-not-merge'"
        ).fetchone()[0]
    assert project_count == 0
    assert user_count == 0


def test_sync_merge_rejects_unknown_columns_without_writes(
    tmp_path, monkeypatch
):
    _initialize(tmp_path, monkeypatch)
    payload = {
        "tables": {
            "projects": [
                {
                    "id": 901,
                    "name": "Unsupported shape",
                    "created_at": "2025-01-01T00:00:00+00:00",
                    "updated_at": "2025-01-01T00:00:00+00:00",
                    "unexpected_column": "must not be discarded",
                }
            ]
        }
    }

    with pytest.raises(ValueError, match="پشتیبانی‌نشده"):
        database.merge_sync_delta(payload)

    with closing(database.get_connection()) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM projects WHERE id = 901"
        ).fetchone()[0] == 0


def test_sync_merge_rejects_same_id_different_record_without_overwrite(
    tmp_path, monkeypatch
):
    _initialize(tmp_path, monkeypatch)
    existing_id = database.create_project(
        "Existing local record", created_by="worker"
    )
    payload = {
        "tables": {
            "projects": [
                {
                    "id": existing_id,
                    "name": "Independent remote record",
                    "created_by": "worker",
                    "created_at": "2024-01-01T00:00:00+00:00",
                    "updated_at": "2026-01-01T00:00:00+00:00",
                }
            ]
        }
    }

    with pytest.raises(ValueError, match="تعارض شناسه"):
        database.merge_sync_delta(payload)

    with closing(database.get_connection()) as connection:
        row = connection.execute(
            "SELECT name FROM projects WHERE id = ?", (existing_id,)
        ).fetchone()
    assert row["name"] == "Existing local record"
