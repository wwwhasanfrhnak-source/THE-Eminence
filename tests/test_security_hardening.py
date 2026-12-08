import sqlite3
import threading
import uuid

import pytest

from electrocalc.auth import permissions, security, sessions, users
from electrocalc.core import audit
from electrocalc.data.database import get_connection


@pytest.fixture
def authenticated_admin():
    username = "security_admin_" + uuid.uuid4().hex[:10]
    device_id = "test-device-" + uuid.uuid4().hex[:8]
    connection = get_connection()
    try:
        connection.execute(
            """
            INSERT INTO users
                (username, password_hash, full_name, role, active,
                 account_status, platform_windows, platform_android,
                 is_superadmin, permissions_version, created_at, updated_at)
            VALUES (?, ?, 'Security test admin', 'admin', 1, 'active',
                    1, 1, 1, 1, '2026-01-01', '2026-01-01')
            """,
            (username, users.hash_password("test-admin-password")),
        )
        connection.commit()
    finally:
        connection.close()

    login = sessions.start_login(
        username, "test-admin-password", platform="windows",
        device_id=device_id, device_name="Security test",
    )
    actor = dict(login["user"])
    actor.update(
        session_token=login["token"],
        session_id=login["session_id"],
        platform="windows",
        device_id=device_id,
    )
    security.set_actor(actor)
    try:
        yield actor
    finally:
        security.clear_actor()


def test_protected_operations_fail_closed_without_actor():
    security.clear_actor()
    assert not security.has("projects.view")
    with pytest.raises(PermissionError, match="باید وارد"):
        security.require("projects.view")
    with pytest.raises(PermissionError, match="باید وارد"):
        security.require_any(("projects.view", "reports.view"))
    with pytest.raises(PermissionError, match="باید وارد"):
        users.create_user("security_no_actor", "secure-password")


def test_set_actor_rejects_untrusted_or_invalid_identity():
    security.clear_actor()
    with pytest.raises(PermissionError, match="نشست احراز"):
        security.set_actor(
            {
                "username": "fake-admin",
                "role": "admin",
                "is_superadmin": 1,
                "platform": "windows",
            }
        )
    with pytest.raises(PermissionError, match="نشست معتبر"):
        security.set_actor(
            {
                "username": "fake-admin",
                "role": "admin",
                "session_token": "invalid",
                "platform": "windows",
            }
        )


def test_authenticated_context_is_revalidated_after_account_disable(
    authenticated_admin,
):
    connection = get_connection()
    try:
        connection.execute(
            "UPDATE users SET active = 0, account_status = 'disabled' "
            "WHERE username = ?",
            (authenticated_admin["username"],),
        )
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(PermissionError, match="نشست معتبر نیست"):
        security.require("users.create")


def test_actor_context_does_not_leak_to_threads_and_can_be_bound(
    authenticated_admin,
):
    failures = []
    worker = threading.Thread(
        target=lambda: _capture_permission_error(failures)
    )
    worker.start()
    worker.join(timeout=3)
    assert failures and isinstance(failures[0], PermissionError)

    inherited = []
    worker = threading.Thread(
        target=security.bind_context(
            lambda: inherited.append(security.require("users.create"))
        )
    )
    worker.start()
    worker.join(timeout=3)
    assert inherited == [True]


def _capture_permission_error(results):
    try:
        security.require("users.create")
    except Exception as exc:
        results.append(exc)


def test_user_management_requires_authorized_actor_and_audits_atomically(
    authenticated_admin, monkeypatch
):
    target_username = "security_target_" + uuid.uuid4().hex[:10]
    original_log = audit.log_action

    def fail_audit(*_args, **_kwargs):
        raise audit.AuditLogError("audit storage unavailable")

    monkeypatch.setattr(audit, "log_action", fail_audit)
    with pytest.raises(audit.AuditLogError):
        users.create_user(target_username, "secure-password")
    assert users.get_user(target_username) is None

    monkeypatch.setattr(audit, "log_action", original_log)
    users.create_user(target_username, "secure-password")
    target_permissions = permissions.get_effective_permissions(
        users.get_user(target_username)
    )
    monkeypatch.setattr(audit, "log_action", fail_audit)
    with pytest.raises(audit.AuditLogError):
        permissions.set_permissions_managed(
            authenticated_admin, target_username, []
        )
    assert permissions.get_effective_permissions(
        users.get_user(target_username)
    ) == target_permissions
    with pytest.raises(audit.AuditLogError):
        users.set_account_status(
            authenticated_admin, target_username, "disabled"
        )
    assert users.get_user(target_username)["active"] == 1

    monkeypatch.setattr(audit, "log_action", original_log)
    security.clear_actor()
    with pytest.raises(PermissionError, match="باید وارد"):
        users.set_account_status(None, target_username, "disabled")


def test_self_password_change_requires_reauthentication_and_revokes_sessions(
    authenticated_admin,
):
    username = authenticated_admin["username"]
    with pytest.raises(PermissionError, match="رمز فعلی"):
        users.change_password(username, "updated-password")

    assert users.login(username, "test-admin-password", platform="windows")
    assert users.change_password(username, "updated-password")
    with pytest.raises(sessions.SessionError):
        sessions.validate_token(authenticated_admin["session_token"])


def test_session_management_rejects_missing_actor(authenticated_admin):
    security.clear_actor()
    with pytest.raises(PermissionError, match="باید وارد"):
        sessions.revoke_user_sessions(authenticated_admin["username"])


def test_regular_user_cannot_create_admin_or_grant_privileges():
    username = "security_engineer_" + uuid.uuid4().hex[:10]
    admin_username = "security_escalation_" + uuid.uuid4().hex[:10]
    target_username = "security_target_" + uuid.uuid4().hex[:10]
    connection = get_connection()
    try:
        connection.execute(
            """
            INSERT INTO users
                (username, password_hash, role, active, account_status,
                 platform_windows, platform_android, is_superadmin,
                 permissions_version, created_at, updated_at)
            VALUES (?, ?, 'engineer', 1, 'active', 1, 0, 0, 1, ?, ?)
            """,
            (username, users.hash_password("engineer-password"),
             "2026-01-01", "2026-01-01"),
        )
        connection.execute(
            """
            INSERT INTO users
            (username, password_hash, role, active, account_status,
             platform_windows, platform_android, is_superadmin,
             permissions_version, created_at, updated_at)
            VALUES (?, ?, 'viewer', 1, 'active', 1, 0, 0, 1, ?, ?)
            """,
            (target_username, users.hash_password("target-password"),
             "2026-01-01", "2026-01-01"),
        )
        for permission in (
            "app.login", "projects.view", "users.create", "users.permissions"
        ):
            connection.execute(
                """
                INSERT INTO user_permissions
                    (username, permission_key, allowed, granted_by, granted_at)
                VALUES (?, ?, 1, 'test', '2026-01-01')
                """,
                (username, permission),
            )
        connection.commit()
    finally:
        connection.close()

    login = sessions.start_login(
        username, "engineer-password", platform="windows",
        device_id="limited-engineer-device",
    )
    actor = dict(login["user"])
    actor.update(
        session_token=login["token"],
        session_id=login["session_id"],
        platform="windows",
        device_id="limited-engineer-device",
    )
    security.set_actor(actor)
    try:
        with pytest.raises(PermissionError):
            users.create_managed_user(
                actor, admin_username, "admin-password", role="admin"
            )
        with pytest.raises(PermissionError):
            permissions.set_permissions_managed(
                actor, target_username, ["users.create", "users.permissions"]
            )
        assert users.get_user(admin_username) is None
    finally:
        security.clear_actor()


def test_session_revocation_rolls_back_if_audit_write_fails(
    authenticated_admin, monkeypatch
):
    session_id = authenticated_admin["session_id"]

    def fail_audit(*_args, **_kwargs):
        raise audit.AuditLogError("audit storage unavailable")

    monkeypatch.setattr(audit, "log_action", fail_audit)
    with pytest.raises(sessions.SessionError, match="ثبت رویداد"):
        sessions.revoke_session(
            session_id, actor=authenticated_admin,
            reason="test-audit-failure",
        )
    assert sessions.validate_token(
        authenticated_admin["session_token"], touch=False
    )["session_id"] == session_id


def test_permission_read_errors_do_not_fall_back_to_legacy_grants(monkeypatch):
    monkeypatch.setattr(
        permissions, "get_connection",
        lambda: (_ for _ in ()).throw(sqlite3.OperationalError("db unavailable")),
    )
    legacy_user = {
        "username": "legacy-user",
        "role": "engineer",
        "permissions": "projects.view",
        "permissions_version": 1,
    }
    with pytest.raises(sqlite3.OperationalError, match="db unavailable"):
        permissions.has_permission(legacy_user, "projects.view")


def test_audit_failure_is_explicit_and_secret_fields_are_redacted(monkeypatch):
    monkeypatch.setattr(
        audit, "get_connection",
        lambda: (_ for _ in ()).throw(sqlite3.OperationalError("db unavailable")),
    )
    with pytest.raises(audit.AuditLogError):
        audit.log_action("user", "login", description="login")

    redacted = audit._safe_log_value(
        '{"password":"plain","token": "bearer-value","note":"visible"}'
    )
    assert "plain" not in redacted
    assert "bearer-value" not in redacted
    assert "visible" in redacted


def test_role_label_alone_does_not_grant_superadmin_privileges():
    assert not permissions.is_superadmin({"role": "admin"})
