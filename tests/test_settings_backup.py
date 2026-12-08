"""تست تنظیمات، قالب‌بندی اعداد و پشتیبان‌گیری."""

from pathlib import Path

import pytest

from electrocalc.auth import security, sessions, users
from electrocalc.core import backup, settings
from electrocalc.data import database


@pytest.fixture
def authenticated_admin(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", tmp_path / "electrocalc.db")
    database.init_db()
    users.create_first_admin("settings_test_admin", "secure-test-password")
    login = sessions.start_login(
        "settings_test_admin", "secure-test-password", platform="windows",
        device_id="settings-test-device",
    )
    actor = dict(login["user"])
    actor.update(
        session_token=login["token"],
        session_id=login["session_id"],
        platform="windows",
    )
    security.set_actor(actor)

    backup_root = tmp_path / "backups"
    backup_root.mkdir()
    monkeypatch.setattr(backup, "BACKUPS_DIR", backup_root)
    monkeypatch.setattr(backup, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(backup, "MEDIA_DIR", tmp_path / "media")
    monkeypatch.setattr(backup, "PROJECT_DIR", tmp_path)
    try:
        yield
    finally:
        security.clear_actor()


def test_settings_roundtrip(authenticated_admin):
    original = settings.get_setting("decimal_places", "2")
    try:
        settings.set_setting("decimal_places", "4")
        assert settings.get_setting("decimal_places") == "4"
        assert settings.decimal_places() == 4
        assert settings.fmt(3.14159265) == "3.1416"
    finally:
        settings.set_setting("decimal_places", original)


def test_invalid_decimal_places_is_clamped(authenticated_admin):
    original = settings.get_setting("decimal_places", "2")
    try:
        settings.set_setting("decimal_places", "99")
        assert settings.decimal_places() == 6
        settings.set_setting("decimal_places", "-3")
        assert settings.decimal_places() == 0
        settings.set_setting("decimal_places", "abc")
        assert settings.decimal_places() == 2
    finally:
        settings.set_setting("decimal_places", original)


def test_float_and_int_helpers_use_defaults_on_bad_values(authenticated_admin):
    original = settings.get_setting("default_voltage", "220")
    try:
        settings.set_setting("default_voltage", "not-a-number")
        assert settings.get_float("default_voltage", 220) == 220.0
        assert settings.get_int("missing_key", 7) == 7
    finally:
        settings.set_setting("default_voltage", original)


def test_backup_create_list_delete(authenticated_admin):
    path = backup.create_backup("تست خودکار")
    path = Path(path)
    assert path.exists()
    assert path.suffix == ".zip"

    names = [item["name"] for item in backup.list_backups()]
    assert path.name in names

    backup.delete_backup(str(path))
    assert not path.exists()
