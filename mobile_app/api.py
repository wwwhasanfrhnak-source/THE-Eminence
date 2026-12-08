"""HTTPS/LAN API client and local session store for the Android app."""

from __future__ import annotations

import json
import os
import ssl
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

TIMEOUT_SECONDS = 8
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
SESSION_FILE = "mobile_session.json"
DEVICE_FILE = "mobile_device.json"
PLATFORM = "android"


class ApiError(Exception):
    def __init__(self, message, status=0):
        super().__init__(message)
        self.status = status


def _app_dir():
    try:
        from kivy.app import App

        app = App.get_running_app()
        if app is not None and app.user_data_dir:
            return Path(app.user_data_dir)
    except Exception:
        pass
    path = Path.home() / ".the_eminence"
    path.mkdir(parents=True, exist_ok=True)
    return path


def normalize_server(server):
    value = str(server or "").strip()
    if not value:
        raise ApiError("آدرس سرور را وارد کنید.")
    if "://" not in value:
        value = "https://" + value
    parts = urlsplit(value)
    scheme = parts.scheme.lower()
    if scheme != "https":
        raise ApiError(
            "همگام‌سازی فقط با HTTPS رمزنگاری‌شده مجاز است؛ "
            "سرور HTTP ناامن پشتیبانی نمی‌شود."
        )
    if not parts.hostname:
        raise ApiError("آدرس سرور معتبر نیست.")
    return value.rstrip("/")


def _tls_context():
    ca_file = os.environ.get("ELECTROCALC_SYNC_CA_FILE", "").strip()
    if not ca_file:
        bundled_ca = _app_dir() / "lan_sync_ca.pem"
        if bundled_ca.is_file():
            ca_file = str(bundled_ca)
    if ca_file:
        context = ssl.create_default_context(cafile=ca_file)
    else:
        try:
            import certifi
            context = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            context = ssl.create_default_context()
    try:
        context.minimum_version = ssl.TLSVersion.TLSv1_2
    except (AttributeError, ValueError):
        pass
    return context


def device_identity():
    path = _app_dir() / DEVICE_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("device_id"):
            return data["device_id"], data.get("device_name") or PLATFORM
    except (OSError, ValueError, TypeError):
        pass
    device_id = str(uuid.uuid4())
    device_name = "Android"
    try:
        from kivy.utils import platform as kivy_platform

        device_name = f"Android ({kivy_platform})"
    except Exception:
        pass
    _write_json(path, {"device_id": device_id, "device_name": device_name})
    return device_id, device_name


def _write_json(path, payload):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        temporary.replace(path)
    except OSError as exc:
        raise ApiError("ذخیره‌سازی محلی برنامه ناموفق بود.") from exc


def _request(server, method, path, payload=None, token=None):
    body = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = normalize_server(server) + path
    request = Request(url, data=body, headers=headers, method=method)
    context = _tls_context()
    try:
        with urlopen(
            request, timeout=TIMEOUT_SECONDS, context=context
        ) as response:
            data = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        try:
            error_body = exc.read(MAX_RESPONSE_BYTES + 1)
            if len(error_body) > MAX_RESPONSE_BYTES:
                raise ValueError("پاسخ خطای سرور بیش از اندازه مجاز است.")
            error_payload = json.loads(error_body.decode("utf-8"))
            message = (
                error_payload.get("error")
                if isinstance(error_payload, dict)
                else ""
            )
        except (UnicodeDecodeError, ValueError):
            message = ""
        raise ApiError(message or f"خطای سرور ({exc.code})", exc.code) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ApiError(f"ارتباط با سرور برقرار نشد: {exc}") from exc
    if len(data) > MAX_RESPONSE_BYTES:
        raise ApiError("پاسخ سرور بیش از اندازه مجاز است.")
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ApiError("پاسخ سرور معتبر نیست.") from exc


def login(server, username, password):
    device_id, device_name = device_identity()
    data = _request(
        server,
        "POST",
        "/v1/login",
        {
            "username": username,
            "password": password,
            "device_id": device_id,
            "device_name": device_name,
        },
    )
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("token"), str)
        or not data["token"].strip()
    ):
        raise ApiError("پاسخ ورود سرور فاقد نشست معتبر است.")
    permissions = data.get("permissions") or []
    if not isinstance(permissions, list) or not all(
        isinstance(permission, str) for permission in permissions
    ):
        raise ApiError("فهرست مجوزهای پاسخ ورود معتبر نیست.")
    token = str(data["token"])
    session = {
        "server": normalize_server(server),
        "token": token,
        "username": username,
        "expires_at": data.get("expires_at", ""),
        "permissions": permissions,
    }
    try:
        save_session(session)
    except ApiError:
        try:
            _request(server, "POST", "/v1/logout", {}, token=token)
        except ApiError as revoke_error:
            raise ApiError(
                "ذخیره امن نشست ناموفق بود و لغو نشست صادرشده در سرور "
                "نیز تأیید نشد؛ مدیر باید نشست را لغو کند."
            ) from revoke_error
        raise
    return data


def me(server, token):
    return _request(server, "GET", "/v1/me", token=token)


def logout(server, token):
    remote_error = None
    if token:
        try:
            _request(server, "POST", "/v1/logout", {}, token=token)
        except ApiError as exc:
            remote_error = exc
    clear_session()
    if remote_error is not None:
        raise ApiError(
            "نشست از این دستگاه پاک شد، اما لغو نشست در سرور تأیید نشد؛ "
            "توکن ممکن است تا انقضا معتبر بماند."
        ) from remote_error


def summary(server, token):
    return _request(server, "GET", "/v1/summary", token=token)


def delta(server, token, since=""):
    query = urlencode({"since": since})
    return _request(server, "GET", f"/v1/delta?{query}", token=token)


def merge(server, token, payload):
    return _request(server, "POST", "/v1/merge", payload, token=token)


def save_session(session):
    path = _app_dir() / SESSION_FILE
    payload = json.dumps(session, ensure_ascii=False).encode("utf-8")
    import secure_store

    try:
        android = secure_store.is_android()
    except secure_store.PlatformDetectionError as exc:
        raise ApiError(
            "تشخیص Android ناموفق بود؛ برای جلوگیری از ذخیره ناامن، "
            "نشست ذخیره نشد."
        ) from exc
    if android:
        if not secure_store.write_encrypted(path, payload):
            raise ApiError(
                "ذخیره نشست در Android Keystore ناموفق بود؛ "
                "برای جلوگیری از ذخیره رمز نشده، ورود لغو شد."
            )
        return
    if secure_store.write_encrypted(path, payload):
        return
    _write_json(path, session)


def load_session():
    path = _app_dir() / SESSION_FILE
    import secure_store

    try:
        android = secure_store.is_android()
    except secure_store.PlatformDetectionError as exc:
        raise ApiError(
            "تشخیص Android ناموفق بود؛ نشست محلی خوانده نشد."
        ) from exc
    try:
        payload = secure_store.read_encrypted(path)
        if payload:
            data = json.loads(payload.decode("utf-8"))
            if (
                isinstance(data, dict)
                and isinstance(data.get("server"), str)
                and data["server"]
                and isinstance(data.get("token"), str)
                and data["token"]
            ):
                return data
    except (UnicodeDecodeError, ValueError, TypeError):
        if android:
            return None
    if android:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if (
            isinstance(data, dict)
            and isinstance(data.get("server"), str)
            and data["server"]
            and isinstance(data.get("token"), str)
            and data["token"]
        ):
            return data
    except (OSError, ValueError, TypeError):
        pass
    return None


def clear_session():
    try:
        (_app_dir() / SESSION_FILE).unlink()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise ApiError("پاک‌کردن نشست محلی ناموفق بود.") from exc
