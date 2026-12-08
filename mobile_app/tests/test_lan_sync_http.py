import hashlib
import hmac
import ipaddress
import sqlite3
import ssl
import sys
import threading
from contextlib import closing
from pathlib import Path
from http.server import ThreadingHTTPServer
from datetime import datetime, timedelta, timezone

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


ROOT = Path(__file__).resolve().parents[2]
MOBILE_APP_DIR = str(ROOT / "mobile_app")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if MOBILE_APP_DIR not in sys.path:
    sys.path.insert(0, MOBILE_APP_DIR)

import api
import database
from electrocalc.core import audit as windows_audit
from core.lan_sync import sync_with_lan_server
from electrocalc.auth.sessions import SessionError
from electrocalc.auth import permissions as windows_permissions
from electrocalc.auth import sessions as windows_sessions
from electrocalc.auth import users as windows_users
from electrocalc.core import lan_sync as windows_sync


WINDOWS_TABLES = {
    "project_members": """
        CREATE TABLE project_members (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL,
            username TEXT NOT NULL
        )
    """,
    "projects": """
        CREATE TABLE projects (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            customer TEXT,
            address TEXT,
            description TEXT,
            status TEXT NOT NULL DEFAULT 'in_progress',
            start_date TEXT,
            end_date TEXT,
            created_by TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT
        )
    """,
    "reports": """
        CREATE TABLE reports (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL,
            author TEXT NOT NULL,
            title TEXT NOT NULL,
            report_date TEXT NOT NULL,
            description TEXT,
            hours REAL DEFAULT 0,
            status TEXT DEFAULT 'pending',
            approved_by TEXT,
            approved_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT
        )
    """,
    "timesheets": """
        CREATE TABLE timesheets (
            id INTEGER PRIMARY KEY,
            username TEXT NOT NULL,
            project_id INTEGER,
            work_date TEXT NOT NULL,
            start_time TEXT,
            end_time TEXT,
            hours REAL DEFAULT 0,
            description TEXT,
            status TEXT DEFAULT 'pending',
            approved_by TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT
        )
    """,
}


@pytest.fixture
def tls_certificate(tmp_path, monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(
            datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
        )
        .not_valid_after(
            datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1)
        )
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                    x509.DNSName("localhost"),
                ]
            ),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(private_key, hashes.SHA256())
    )
    cert_path = tmp_path / "sync-test-cert.pem"
    key_path = tmp_path / "sync-test-key.pem"
    cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    monkeypatch.setenv("ELECTROCALC_SYNC_CA_FILE", str(cert_path))
    return cert_path, key_path


@pytest.fixture
def windows_api(tmp_path, monkeypatch, tls_certificate):
    windows_db = tmp_path / "windows.db"
    with closing(sqlite3.connect(str(windows_db))) as connection:
        connection.row_factory = sqlite3.Row
        for statement in WINDOWS_TABLES.values():
            connection.execute(statement)
        connection.execute(
            """
            CREATE TABLE audit_log (
                id INTEGER PRIMARY KEY,
                username TEXT, action TEXT, object_type TEXT, object_id TEXT,
                description TEXT, old_value TEXT, new_value TEXT, status TEXT,
                platform TEXT, device_id TEXT, ip_address TEXT, created_at TEXT
            )
            """
        )
        connection.commit()

    def connect_windows_db():
        connection = sqlite3.connect(str(windows_db))
        connection.row_factory = sqlite3.Row
        return connection

    monkeypatch.setattr(windows_sync, "get_connection", connect_windows_db)
    monkeypatch.setattr(windows_audit, "get_connection", connect_windows_db)

    permissions = {
        "sync.manage",
        "projects.view",
        "projects.create",
        "projects.edit",
        "reports.view",
        "reports.create",
        "reports.approve",
        "timesheets.view",
        "timesheets.create",
        "timesheets.approve",
    }
    worker = {
        "username": "worker",
        "role": "engineer",
        "is_superadmin": 0,
        "permissions": sorted(permissions),
        "permissions_version": 1,
        "active": 1,
        "account_status": "active",
    }
    users = {"worker": worker}

    def start_login(username, password, **_kwargs):
        if username != "worker" or password != "correct-password":
            raise SessionError("نام کاربری یا رمز عبور نادرست است.")
        return {
            "token": "windows-session-token",
            "expires_at": "2099-01-01T00:00:00",
            "session_id": 41,
            "user": worker,
            "permissions": permissions,
        }

    monkeypatch.setattr(windows_sessions, "start_login", start_login)
    monkeypatch.setattr(windows_users, "get_user", lambda username: users.get(username))
    monkeypatch.setattr(windows_users, "safe_user_dict", lambda user: dict(user))
    monkeypatch.setattr(
        windows_users,
        "active_status",
        lambda user: bool(user and user.get("active")),
    )

    def has_permission(user, permission):
        return bool(
            user
            and (
                permission in user.get("permissions", ())
                or "sync.manage" in user.get("permissions", ())
                and permission.startswith("sync.")
            )
        )

    monkeypatch.setattr(windows_permissions, "has_permission", has_permission)

    service = windows_sync.LanSyncService.__new__(windows_sync.LanSyncService)
    service.device_id = "windows-device"
    service.pin = "123456"
    service._lock = threading.RLock()
    service._challenges = {}
    service._sessions = {}

    def resolve_token(token):
        if token != "windows-session-token":
            raise SessionError("نشست معتبر نیست.")
        return {
            "username": "worker",
            "platform": "android",
            "kind": "user",
            "session_id": 41,
        }

    service.resolve_token = resolve_token
    service._user_for = lambda username: users.get(username)

    server = ThreadingHTTPServer(("127.0.0.1", 0), windows_sync._make_handler(service))
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.minimum_version = ssl.TLSVersion.TLSv1_2
    server_context.load_cert_chain(
        certfile=str(tls_certificate[0]), keyfile=str(tls_certificate[1])
    )
    server.socket = server_context.wrap_socket(server.socket, server_side=True)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    yield (
        "https://127.0.0.1:{}".format(server.server_address[1]),
        windows_db,
        users,
        permissions,
        service,
    )

    server.shutdown()
    server.server_close()
    thread.join(timeout=3)


@pytest.fixture
def mobile_database(tmp_path, monkeypatch):
    path = tmp_path / "android.db"
    monkeypatch.setattr(database, "get_database_path", lambda: path)
    database.initialize_database()
    monkeypatch.setattr(api, "_app_dir", lambda: tmp_path / "android-app")
    return path


def _login(server, monkeypatch, password="correct-password"):
    monkeypatch.setattr(
        api,
        "device_identity",
        lambda: ("android-device", "Android test"),
    )
    return api.login(server, "worker", password)


def _pairing_service():
    service = windows_sync.LanSyncService.__new__(windows_sync.LanSyncService)
    service.pin = "123456"
    service._lock = threading.RLock()
    service._challenges = {}
    service._sessions = {}
    return service


def _pairing_payload(service, username):
    challenge = service.create_challenge()
    client_nonce = "android-client-nonce"
    device_id = "android-device"
    proof = hmac.new(
        service.pin.encode("ascii"),
        f"{challenge}:{client_nonce}:{device_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return {
        "challenge": challenge,
        "client_nonce": client_nonce,
        "device_id": device_id,
        "proof": proof,
        "username": username,
    }


@pytest.fixture
def isolated_pairing_audit(tmp_path, monkeypatch):
    audit_path = tmp_path / "pairing-audit.db"
    with closing(sqlite3.connect(str(audit_path))) as connection:
        connection.execute(
            """
            CREATE TABLE audit_log (
                id INTEGER PRIMARY KEY,
                username TEXT, action TEXT, object_type TEXT, object_id TEXT,
                description TEXT, old_value TEXT, new_value TEXT, status TEXT,
                platform TEXT, device_id TEXT, ip_address TEXT, created_at TEXT
            )
            """
        )
        connection.commit()

    def connect_audit_db():
        connection = sqlite3.connect(str(audit_path))
        connection.row_factory = sqlite3.Row
        return connection

    monkeypatch.setattr(windows_audit, "get_connection", connect_audit_db)
    return audit_path


def test_pairing_rejects_anonymous_sync_sessions():
    service = _pairing_service()
    payload = _pairing_payload(service, "")

    with pytest.raises(PermissionError, match="نشست کاربری"):
        service.verify_pairing(payload)

    assert service._sessions == {}


def test_pairing_rejects_users_without_sync_permission(
    monkeypatch, isolated_pairing_audit
):
    service = _pairing_service()
    payload = _pairing_payload(service, "worker")
    user = {"username": "worker", "active": 1}
    monkeypatch.setattr(windows_users, "get_user", lambda _username: user)
    monkeypatch.setattr(windows_users, "active_status", lambda _user: True)
    monkeypatch.setattr(
        windows_permissions, "has_permission", lambda _user, _permission: False
    )

    with pytest.raises(PermissionError, match="مجاز به همگام‌سازی"):
        service.verify_pairing(payload, authenticated_username="worker")

    assert service._sessions == {}


def test_pairing_session_is_bound_to_authorized_user(
    monkeypatch, isolated_pairing_audit
):
    service = _pairing_service()
    payload = _pairing_payload(service, "worker")
    user = {"username": "worker", "active": 1}
    monkeypatch.setattr(windows_users, "get_user", lambda _username: user)
    monkeypatch.setattr(windows_users, "active_status", lambda _user: True)
    monkeypatch.setattr(
        windows_permissions,
        "has_permission",
        lambda _user, permission: permission == "sync.manage",
    )

    token = service.verify_pairing(payload, authenticated_username="worker")

    assert service.resolve_token(token)["username"] == "worker"


def test_paired_sync_token_is_revoked_when_user_loses_sync_grant(
    monkeypatch, isolated_pairing_audit
):
    service = _pairing_service()
    payload = _pairing_payload(service, "worker")
    user = {"username": "worker", "active": 1}
    monkeypatch.setattr(windows_users, "get_user", lambda _username: user)
    monkeypatch.setattr(windows_users, "active_status", lambda _user: True)
    monkeypatch.setattr(
        windows_permissions,
        "has_permission",
        lambda _user, permission: permission == "sync.manage",
    )
    token = service.verify_pairing(payload, authenticated_username="worker")
    monkeypatch.setattr(
        windows_permissions, "has_permission", lambda *_args: False
    )

    with pytest.raises(PermissionError, match="دیگر مجاز"):
        service.resolve_token(token)
    assert token not in service._sessions


def test_lan_sync_server_refuses_to_start_without_tls_certificate(
    monkeypatch,
):
    monkeypatch.delenv(windows_sync.TLS_CERT_ENV, raising=False)
    monkeypatch.delenv(windows_sync.TLS_KEY_ENV, raising=False)
    with pytest.raises(RuntimeError, match="گواهی TLS"):
        windows_sync._server_tls_context()


def test_windows_sync_client_refuses_plain_http():
    with pytest.raises(ValueError, match="فقط از طریق HTTPS"):
        windows_sync.LanSyncService._request_json(
            "GET", "http://127.0.0.1:8443/v1/me"
        )


def test_windows_and_android_clients_reject_untrusted_tls_certificate(
    windows_api, tmp_path, monkeypatch
):
    server, _windows_db, _users, _permissions, _service = windows_api
    untrusted_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    untrusted_name = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")]
    )
    untrusted_certificate = (
        x509.CertificateBuilder()
        .subject_name(untrusted_name)
        .issuer_name(untrusted_name)
        .public_key(untrusted_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(
            datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
        )
        .not_valid_after(
            datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1)
        )
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(untrusted_key, hashes.SHA256())
    )
    untrusted_ca = tmp_path / "untrusted-ca.pem"
    untrusted_ca.write_bytes(
        untrusted_certificate.public_bytes(serialization.Encoding.PEM)
    )
    monkeypatch.setenv("ELECTROCALC_SYNC_CA_FILE", str(untrusted_ca))

    with pytest.raises(api.ApiError, match="ارتباط با سرور برقرار نشد"):
        api._request(server, "GET", "/v1/me", token="windows-session-token")
    with pytest.raises(ConnectionError, match="ارتباط با دستگاه ناموفق"):
        windows_sync.LanSyncService._request_json(
            "GET",
            f"{server}/v1/me",
            headers={"Authorization": "Bearer windows-session-token"},
        )


def test_android_client_matches_windows_https_login_delta_and_merge(
    windows_api, mobile_database, monkeypatch
):
    server, windows_db, _users, _permissions, _service = windows_api
    login = _login(server, monkeypatch)
    assert login["token"] == "windows-session-token"
    assert login["user"]["username"] == "worker"

    local_project_id = database.create_project("Android project", created_by="worker")
    result = sync_with_lan_server(
        server,
        login["token"],
        "worker",
        set(login["permissions"]),
    )

    assert result["ok"] is True
    assert result["sent"] == 1
    with closing(sqlite3.connect(str(windows_db))) as connection:
        project = connection.execute(
            "SELECT name, created_by FROM projects WHERE id = ?",
            (local_project_id,),
        ).fetchone()
    assert project == ("Android project", "worker")


def test_windows_api_rejects_bad_credentials_and_invalid_bearer(
    windows_api, monkeypatch
):
    server = windows_api[0]
    with pytest.raises(api.ApiError) as login_error:
        _login(server, monkeypatch, password="wrong-password")
    assert login_error.value.status == 401

    with pytest.raises(api.ApiError) as token_error:
        api.delta(server, "not-a-valid-token")
    assert token_error.value.status == 401
    with pytest.raises(api.ApiError) as merge_error:
        api.merge(
            server,
            "not-a-valid-token",
            {"tables": {"projects": []}},
        )
    assert merge_error.value.status == 401


def test_pending_pairing_challenges_are_bounded():
    service = _pairing_service()
    for _ in range(windows_sync.MAX_PENDING_CHALLENGES + 64):
        service.create_challenge()
    assert len(service._challenges) <= windows_sync.MAX_PENDING_CHALLENGES


def test_internal_sync_errors_are_not_leaked_to_clients(windows_api):
    server, _windows_db, _users, _permissions, service = windows_api
    sentinel = "INTERNAL-DB-SECRET-42"

    def explode(_payload, _username):
        raise RuntimeError(sentinel)

    service.merge_delta = explode
    with pytest.raises(api.ApiError) as error:
        api.merge(server, "windows-session-token", {"tables": {}})
    assert error.value.status == 500
    assert sentinel not in str(error.value)
    assert "خطای داخلی" in str(error.value)


def test_pair_endpoint_requires_authenticated_user(windows_api):
    server = windows_api[0]
    with pytest.raises(api.ApiError) as error:
        api._request(server, "POST", "/v1/pair", {})
    assert error.value.status == 401


def test_pair_endpoint_binds_identity_to_authenticated_session(
    windows_api, monkeypatch
):
    server, _windows_db, _users, _permissions, service = windows_api
    login = _login(server, monkeypatch)
    payload = _pairing_payload(service, "worker")

    response = api._request(
        server, "POST", "/v1/pair", payload, token=login["token"]
    )

    assert service._pair_session(response["token"])["username"] == "worker"


def test_sync_requires_client_grant_and_windows_rejects_ungranted_merge(
    windows_api, monkeypatch
):
    server, _windows_db, users, _permissions, _service = windows_api
    _login(server, monkeypatch)

    with pytest.raises(PermissionError):
        sync_with_lan_server(
            server, "windows-session-token", "worker", {"projects.view"}
        )
    users["worker"]["permissions"] = ["projects.view"]
    with pytest.raises(api.ApiError) as merge_error:
        api.merge(
            server,
            "windows-session-token",
            {"tables": {"projects": []}},
        )
    assert merge_error.value.status == 403


def test_android_client_reports_connection_failure():
    with pytest.raises(api.ApiError, match="ارتباط با سرور برقرار نشد"):
        api.delta("https://127.0.0.1:1", "token")


def test_repeated_merge_is_idempotent_and_preserves_existing_row(
    windows_api, monkeypatch
):
    server, windows_db, _users, _permissions, _service = windows_api
    login = _login(server, monkeypatch)
    timestamp = "2025-01-02T03:04:05.000000+00:00"
    payload = {
        "tables": {
            "projects": [
                {
                    "id": 20,
                    "name": "First version",
                    "created_by": "worker",
                    "created_at": timestamp,
                    "updated_at": timestamp,
                }
            ]
        }
    }

    assert api.merge(server, login["token"], payload)["merged"] == 1
    assert api.merge(server, login["token"], payload)["merged"] == 0
    with closing(sqlite3.connect(str(windows_db))) as connection:
        row = connection.execute(
            "SELECT name, updated_at FROM projects WHERE id = 20"
        ).fetchone()
    assert row == ("First version", timestamp)


def test_windows_sync_watermark_uses_earliest_snapshot():
    local = {"generated_at": "2025-01-02T03:04:06+00:00"}
    remote = {"generated_at": "2025-01-02T03:04:05+00:00"}

    assert windows_sync._sync_snapshot_watermark(local, remote) == (
        "2025-01-02T03:04:05.000000+00:00"
    )


def test_windows_merge_rejects_bad_rows_without_partial_writes(
    windows_api, monkeypatch
):
    server, windows_db, _users, _permissions, _service = windows_api
    login = _login(server, monkeypatch)
    response = {
        "tables": {
            "projects": [
                {
                    "id": 31,
                    "name": "Valid before malformed",
                    "created_by": "worker",
                    "created_at": "2025-01-01T00:00:00+00:00",
                    "updated_at": "2025-01-01T00:00:00+00:00",
                },
                {
                    "id": 32,
                    "name": "Missing updated timestamp",
                    "created_by": "worker",
                    "created_at": "2025-01-02T00:00:00+00:00",
                },
            ]
        }
    }

    with pytest.raises(api.ApiError) as error:
        api.merge(server, login["token"], response)

    assert error.value.status == 400
    with closing(sqlite3.connect(str(windows_db))) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM projects"
        ).fetchone()[0] == 0


def test_windows_merge_rejects_unknown_columns(windows_api, monkeypatch):
    server, windows_db, _users, _permissions, _service = windows_api
    login = _login(server, monkeypatch)
    payload = {
        "tables": {
            "projects": [
                {
                    "id": 33,
                    "name": "Unsupported shape",
                    "created_by": "worker",
                    "created_at": "2025-01-01T00:00:00+00:00",
                    "updated_at": "2025-01-01T00:00:00+00:00",
                    "unexpected_column": "must not be discarded",
                }
            ]
        }
    }

    with pytest.raises(api.ApiError) as error:
        api.merge(server, login["token"], payload)

    assert error.value.status == 400
    with closing(sqlite3.connect(str(windows_db))) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM projects"
        ).fetchone()[0] == 0


def test_windows_merge_rejects_unsupported_tables(windows_api, monkeypatch):
    server, windows_db, _users, _permissions, _service = windows_api
    login = _login(server, monkeypatch)

    with pytest.raises(api.ApiError) as error:
        api.merge(
            server,
            login["token"],
            {"tables": {"users": [{"id": 1, "created_at": "2025-01-01"}]}},
        )

    assert error.value.status == 400
    with closing(sqlite3.connect(str(windows_db))) as connection:
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'users'"
        ).fetchone() is None


def test_windows_merge_rejects_rows_owned_by_another_user(
    windows_api, monkeypatch
):
    server, windows_db, users, _permissions, _service = windows_api
    login = _login(server, monkeypatch)
    users["worker"]["permissions"] = [
        "sync.manage", "reports.view", "reports.create"
    ]
    payload = {
        "tables": {
            "reports": [
                {
                    "id": 7,
                    "project_id": 1,
                    "author": "someone-else",
                    "title": "Foreign report",
                    "report_date": "2025-01-01",
                    "created_at": "2025-01-01T00:00:00+00:00",
                    "updated_at": "2025-01-01T00:00:00+00:00",
                }
            ]
        }
    }

    with pytest.raises(api.ApiError) as error:
        api.merge(server, login["token"], payload)

    assert error.value.status == 403
    with closing(sqlite3.connect(str(windows_db))) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM reports"
        ).fetchone()[0] == 0


@pytest.mark.parametrize(
    ("table", "row"),
    [
        (
            "reports",
            {
                "id": 51,
                "project_id": 1,
                "author": "worker",
                "title": "Forged approved report",
                "report_date": "2025-01-01",
                "status": "approved",
                "approved_by": "worker",
                "approved_at": "2025-01-01T00:00:00+00:00",
                "created_at": "2025-01-01T00:00:00+00:00",
                "updated_at": "2025-01-01T00:00:00+00:00",
            },
        ),
        (
            "timesheets",
            {
                "id": 52,
                "username": "worker",
                "project_id": 1,
                "work_date": "2025-01-01",
                "hours": 8,
                "status": "approved",
                "approved_by": "worker",
                "created_at": "2025-01-01T00:00:00+00:00",
                "updated_at": "2025-01-01T00:00:00+00:00",
            },
        ),
    ],
)
def test_create_permission_cannot_approve_through_sync(
    windows_api, monkeypatch, table, row
):
    server, windows_db, users, _permissions, _service = windows_api
    users["worker"]["permissions"] = [
        "sync.manage",
        "reports.view",
        "reports.create",
        "timesheets.view",
        "timesheets.create",
    ]
    login = _login(server, monkeypatch)

    with pytest.raises(api.ApiError) as error:
        api.merge(server, login["token"], {"tables": {table: [row]}})

    assert error.value.status == 403
    with closing(sqlite3.connect(str(windows_db))) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM {}".format(table)
        ).fetchone()[0] == 0


def test_create_permission_cannot_take_over_another_users_report(
    windows_api, monkeypatch
):
    server, windows_db, users, _permissions, _service = windows_api
    users["worker"]["permissions"] = [
        "sync.manage", "reports.view", "reports.create"
    ]
    login = _login(server, monkeypatch)
    created_at = "2025-01-01T00:00:00+00:00"
    with closing(sqlite3.connect(str(windows_db))) as connection:
        connection.execute(
            "INSERT INTO reports "
            "(id, project_id, author, title, report_date, created_at, updated_at) "
            "VALUES (53, 1, 'another-user', 'Original', '2025-01-01', ?, ?)",
            (created_at, created_at),
        )
        connection.commit()

    payload = {
        "tables": {
            "reports": [
                {
                    "id": 53,
                    "project_id": 1,
                    "author": "worker",
                    "title": "Taken over",
                    "report_date": "2025-01-01",
                    "created_at": created_at,
                    "updated_at": "2026-01-01T00:00:00+00:00",
                }
            ]
        }
    }
    with pytest.raises(api.ApiError) as error:
        api.merge(server, login["token"], payload)

    assert error.value.status == 403
    with closing(sqlite3.connect(str(windows_db))) as connection:
        row = connection.execute(
            "SELECT author, title FROM reports WHERE id = 53"
        ).fetchone()
    assert row == ("another-user", "Original")


def test_edit_grant_can_update_owned_report_but_cannot_create_one(
    windows_api, monkeypatch
):
    server, windows_db, users, _permissions, _service = windows_api
    users["worker"]["permissions"] = [
        "sync.manage", "reports.view", "reports.edit"
    ]
    login = _login(server, monkeypatch)
    created_at = "2025-01-01T00:00:00+00:00"
    with closing(sqlite3.connect(str(windows_db))) as connection:
        connection.execute(
            "INSERT INTO reports "
            "(id, project_id, author, title, report_date, created_at, updated_at) "
            "VALUES (55, 1, 'worker', 'Original', '2025-01-01', ?, ?)",
            (created_at, created_at),
        )
        connection.commit()

    new_report = {
        "id": 56,
        "project_id": 1,
        "author": "worker",
        "title": "Should not be created",
        "report_date": "2025-01-01",
        "created_at": created_at,
        "updated_at": "2026-01-01T00:00:00+00:00",
    }
    with pytest.raises(api.ApiError) as error:
        api.merge(server, login["token"], {"tables": {"reports": [new_report]}})
    assert error.value.status == 403

    updated_report = dict(new_report, id=55, title="Updated existing")
    assert api.merge(
        server, login["token"], {"tables": {"reports": [updated_report]}}
    )["merged"] == 1
    with closing(sqlite3.connect(str(windows_db))) as connection:
        rows = dict(connection.execute("SELECT id, title FROM reports"))
    assert rows == {55: "Updated existing"}


def test_create_grant_cannot_edit_existing_owned_report(
    windows_api, monkeypatch
):
    server, windows_db, users, _permissions, _service = windows_api
    users["worker"]["permissions"] = [
        "sync.manage", "reports.view", "reports.create"
    ]
    login = _login(server, monkeypatch)
    created_at = "2025-01-01T00:00:00+00:00"
    with closing(sqlite3.connect(str(windows_db))) as connection:
        connection.execute(
            "INSERT INTO reports "
            "(id, project_id, author, title, report_date, created_at, updated_at) "
            "VALUES (57, 1, 'worker', 'Original', '2025-01-01', ?, ?)",
            (created_at, created_at),
        )
        connection.commit()

    updated = {
        "id": 57,
        "project_id": 1,
        "author": "worker",
        "title": "Unauthorized edit",
        "report_date": "2025-01-01",
        "created_at": created_at,
        "updated_at": "2026-01-01T00:00:00+00:00",
    }
    with pytest.raises(api.ApiError) as error:
        api.merge(server, login["token"], {"tables": {"reports": [updated]}})

    assert error.value.status == 403
    with closing(sqlite3.connect(str(windows_db))) as connection:
        row = connection.execute(
            "SELECT title FROM reports WHERE id = 57"
        ).fetchone()
    assert row == ("Original",)


def test_approval_grant_cannot_edit_report_content(
    windows_api, monkeypatch
):
    server, windows_db, users, _permissions, _service = windows_api
    users["worker"]["permissions"] = [
        "sync.manage", "reports.view", "reports.approve"
    ]
    login = _login(server, monkeypatch)
    created_at = "2025-01-01T00:00:00+00:00"
    with closing(sqlite3.connect(str(windows_db))) as connection:
        connection.execute(
            "INSERT INTO reports "
            "(id, project_id, author, title, report_date, created_at, updated_at) "
            "VALUES (58, 1, 'someone-else', 'Original', '2025-01-01', ?, ?)",
            (created_at, created_at),
        )
        connection.commit()

    updated = {
        "id": 58,
        "project_id": 1,
        "author": "someone-else",
        "title": "Unauthorized content change",
        "report_date": "2025-01-01",
        "status": "approved",
        "approved_by": "worker",
        "approved_at": "2026-01-01T00:00:00+00:00",
        "created_at": created_at,
        "updated_at": "2026-01-01T00:00:00+00:00",
    }
    with pytest.raises(api.ApiError) as error:
        api.merge(server, login["token"], {"tables": {"reports": [updated]}})

    assert error.value.status == 403
    with closing(sqlite3.connect(str(windows_db))) as connection:
        row = connection.execute(
            "SELECT title, status FROM reports WHERE id = 58"
        ).fetchone()
    assert row == ("Original", "pending")


def test_approval_grant_can_approve_without_edit_grant(
    windows_api, monkeypatch
):
    server, windows_db, users, _permissions, _service = windows_api
    users["worker"]["permissions"] = [
        "sync.manage", "reports.view", "reports.approve"
    ]
    login = _login(server, monkeypatch)
    created_at = "2025-01-01T00:00:00+00:00"
    with closing(sqlite3.connect(str(windows_db))) as connection:
        connection.execute(
            "INSERT INTO reports "
            "(id, project_id, author, title, report_date, created_at, updated_at) "
            "VALUES (59, 1, 'someone-else', 'Original', '2025-01-01', ?, ?)",
            (created_at, created_at),
        )
        connection.commit()

    updated = {
        "id": 59,
        "project_id": 1,
        "author": "someone-else",
        "title": "Original",
        "report_date": "2025-01-01",
        "status": "approved",
        "approved_by": "worker",
        "approved_at": "2026-01-01T00:00:00+00:00",
        "created_at": created_at,
        "updated_at": "2026-01-01T00:00:00+00:00",
    }
    assert api.merge(
        server, login["token"], {"tables": {"reports": [updated]}}
    )["merged"] == 1
    with closing(sqlite3.connect(str(windows_db))) as connection:
        row = connection.execute(
            "SELECT title, status, approved_by FROM reports WHERE id = 59"
        ).fetchone()
    assert row == ("Original", "approved", "worker")


def test_windows_merge_rejects_same_id_different_project(
    windows_api, monkeypatch
):
    server, windows_db, _users, _permissions, _service = windows_api
    login = _login(server, monkeypatch)
    with closing(sqlite3.connect(str(windows_db))) as connection:
        connection.execute(
            "INSERT INTO projects "
            "(id, name, created_by, created_at, updated_at) "
            "VALUES (54, 'Existing', 'worker', ?, ?)",
            (
                "2024-01-01T00:00:00+00:00",
                "2024-01-01T00:00:00+00:00",
            ),
        )
        connection.commit()

    payload = {
        "tables": {
            "projects": [
                {
                    "id": 54,
                    "name": "Independent",
                    "created_by": "worker",
                    "created_at": "2025-01-01T00:00:00+00:00",
                    "updated_at": "2025-01-02T00:00:00+00:00",
                }
            ]
        }
    }
    with pytest.raises(api.ApiError) as error:
        api.merge(server, login["token"], payload)

    assert error.value.status == 400
    with closing(sqlite3.connect(str(windows_db))) as connection:
        row = connection.execute(
            "SELECT name FROM projects WHERE id = 54"
        ).fetchone()
    assert row == ("Existing",)


def test_newer_conflict_wins_and_unrelated_windows_data_is_preserved(
    windows_api, mobile_database, monkeypatch
):
    server, windows_db, _users, _permissions, _service = windows_api
    login = _login(server, monkeypatch)
    with closing(sqlite3.connect(str(windows_db))) as connection:
        connection.execute(
            "INSERT INTO projects "
            "(id, name, created_by, created_at, updated_at) "
            "VALUES (1, 'Windows stale', 'worker', ?, ?)",
            (
                "2024-01-01T00:00:00.000000+00:00",
                "2024-01-01T00:00:00.000000+00:00",
            ),
        )
        connection.execute(
            "INSERT INTO projects "
            "(id, name, created_by, created_at, updated_at) "
            "VALUES (9, 'Unrelated existing', 'worker', ?, ?)",
            (
                "2025-01-01T00:00:00.000000+00:00",
                "2025-01-01T00:00:00.000000+00:00",
            ),
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT)"
        )
        connection.execute("INSERT INTO users VALUES (1, 'preserve-me')")
        connection.commit()

    local_id = database.create_project("Android newer", created_by="worker")
    with closing(database.get_connection()) as connection:
        local_created_at = connection.execute(
            "SELECT created_at FROM projects WHERE id = ?", (local_id,)
        ).fetchone()["created_at"]
        connection.execute(
            "UPDATE projects SET id = 1, updated_at = ? "
            "WHERE id = ?",
            (
                local_created_at,
                local_id,
            ),
        )
        connection.commit()

    with closing(sqlite3.connect(str(windows_db))) as connection:
        connection.execute(
            "UPDATE projects SET created_at = ? WHERE id = 1",
            (local_created_at,),
        )
        connection.commit()

    sync_with_lan_server(
        server, login["token"], "worker", set(login["permissions"])
    )

    with closing(sqlite3.connect(str(windows_db))) as connection:
        projects = dict(connection.execute("SELECT id, name FROM projects"))
        user = connection.execute("SELECT username FROM users WHERE id = 1").fetchone()
    assert projects[1] == "Android newer"
    assert projects[9] == "Unrelated existing"
    assert user == ("preserve-me",)


def test_user_without_sync_grant_cannot_read_or_merge_other_users_data(
    windows_api, monkeypatch
):
    server, windows_db, users, _permissions, _service = windows_api
    _login(server, monkeypatch)
    users["worker"]["permissions"] = ["projects.view"]
    with closing(sqlite3.connect(str(windows_db))) as connection:
        connection.execute(
            "INSERT INTO projects "
            "(id, name, created_by, created_at, updated_at) "
            "VALUES (4, 'Private project', 'someone-else', ?, ?)",
            ("2025-01-01", "2025-01-01"),
        )
        connection.commit()

    delta = api.delta(server, "windows-session-token")
    assert delta["tables"].get("projects", []) == []
    with pytest.raises(api.ApiError) as merge_error:
        api.merge(
            server,
            "windows-session-token",
            {"tables": {"projects": []}},
        )
    assert merge_error.value.status == 403
