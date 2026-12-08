import sys
from pathlib import Path
from types import ModuleType

import pytest


MOBILE_APP_DIR = str(Path(__file__).resolve().parents[1])
if MOBILE_APP_DIR not in sys.path:
    sys.path.insert(0, MOBILE_APP_DIR)

import api
import secure_store


def test_android_session_is_not_written_as_plaintext_on_keystore_failure(
    tmp_path, monkeypatch
):
    session_path = tmp_path / api.SESSION_FILE
    monkeypatch.setattr(api, "_app_dir", lambda: tmp_path)
    monkeypatch.setattr(secure_store, "is_android", lambda: True)
    monkeypatch.setattr(secure_store, "write_encrypted", lambda *_args: False)

    with pytest.raises(api.ApiError, match="Android Keystore"):
        api.save_session(
            {"server": "https://server.example", "token": "sensitive-token"}
        )

    assert not session_path.exists()
    assert not session_path.with_suffix(session_path.suffix + ".tmp").exists()


def test_android_session_loader_never_reads_legacy_plaintext(
    tmp_path, monkeypatch
):
    session_path = tmp_path / api.SESSION_FILE
    session_path.write_text(
        '{"server":"https://server.example","token":"legacy-token"}',
        encoding="utf-8",
    )
    monkeypatch.setattr(api, "_app_dir", lambda: tmp_path)
    monkeypatch.setattr(secure_store, "is_android", lambda: True)
    monkeypatch.setattr(secure_store, "read_encrypted", lambda _path: None)

    assert api.load_session() is None


def test_login_revokes_server_token_when_secure_persistence_fails(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(api, "_app_dir", lambda: tmp_path)
    monkeypatch.setattr(api, "device_identity", lambda: ("device", "Android"))
    monkeypatch.setattr(secure_store, "is_android", lambda: True)
    monkeypatch.setattr(secure_store, "write_encrypted", lambda *_args: False)
    calls = []

    def request(_server, method, path, payload=None, token=None):
        calls.append((method, path, token))
        if path == "/v1/login":
            return {"token": "issued-token", "permissions": []}
        return {"ok": True}

    monkeypatch.setattr(api, "_request", request)

    with pytest.raises(api.ApiError, match="Android Keystore"):
        api.login("https://server.example", "worker", "password")

    assert calls == [
        ("POST", "/v1/login", None),
        ("POST", "/v1/logout", "issued-token"),
    ]


def test_login_rejects_malformed_session_response(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "_app_dir", lambda: tmp_path)
    monkeypatch.setattr(api, "device_identity", lambda: ("device", "Android"))
    monkeypatch.setattr(
        api,
        "_request",
        lambda *_args, **_kwargs: {"token": ["not-a-token"], "permissions": []},
    )

    with pytest.raises(api.ApiError, match="نشست معتبر"):
        api.login("https://server.example", "worker", "password")

    assert not (tmp_path / api.SESSION_FILE).exists()


def test_android_platform_detection_failure_never_falls_back_to_plaintext(
    tmp_path, monkeypatch
):
    session_path = tmp_path / api.SESSION_FILE
    monkeypatch.setattr(api, "_app_dir", lambda: tmp_path)

    def detection_failure():
        raise secure_store.PlatformDetectionError("platform unavailable")

    monkeypatch.setattr(secure_store, "is_android", detection_failure)
    with pytest.raises(api.ApiError, match="تشخیص Android ناموفق"):
        api.save_session(
            {"server": "https://server.example", "token": "sensitive-token"}
        )
    assert not session_path.exists()


def test_android_runtime_marker_with_failed_kivy_detection_fails_closed(
    monkeypatch,
):
    kivy_module = ModuleType("kivy")
    utils_module = ModuleType("kivy.utils")
    utils_module.platform = "linux"
    kivy_module.utils = utils_module
    monkeypatch.setitem(sys.modules, "kivy", kivy_module)
    monkeypatch.setitem(sys.modules, "kivy.utils", utils_module)
    monkeypatch.setenv("ANDROID_ARGUMENT", "1")

    with pytest.raises(secure_store.PlatformDetectionError):
        secure_store.is_android()


def test_logout_surfaces_remote_revocation_failure_after_local_clear(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(api, "_app_dir", lambda: tmp_path)
    (tmp_path / api.SESSION_FILE).write_text(
        '{"server":"https://server.example","token":"sensitive-token"}',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        api,
        "_request",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            api.ApiError("server unavailable")
        ),
    )

    with pytest.raises(api.ApiError, match="لغو نشست در سرور تأیید نشد"):
        api.logout("https://server.example", "sensitive-token")
    assert not (tmp_path / api.SESSION_FILE).exists()


def test_http_sync_server_is_rejected():
    with pytest.raises(api.ApiError, match="فقط با HTTPS"):
        api.normalize_server("http://192.168.1.10:8443")
