"""نشست‌های احراز هویت، دستگاه‌های مجاز و لغو دسترسی.

توکن نشست فقط یک‌بار به کلاینت داده می‌شود و در پایگاه داده به شکل
SHA-256 ذخیره می‌شود. هر درخواست/بررسی دوره‌ای، وضعیت حساب، پلتفرم،
دستگاه و مجوز ورود را از پایگاه داده دوباره می‌خواند.
"""

from __future__ import annotations

import hashlib
import secrets
import socket
import sqlite3
import uuid
from datetime import datetime, timedelta

from electrocalc.auth import catalog, permissions
from electrocalc.data.database import get_connection

SESSION_HOURS = 12
MAX_SESSIONS_PER_USER = 25


class SessionError(PermissionError):
    """نشست نامعتبر/منقضی/لغوشده."""


def _now():
    return datetime.now().isoformat()


def _hash_token(token):
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def _user_row_by_username(conn, username):
    return conn.execute(
        "SELECT * FROM users WHERE username = ?", (username,)
    ).fetchone()


def _col(user, name, default=""):
    try:
        value = user[name]
    except (KeyError, IndexError, TypeError):
        return default
    return default if value is None else value


def _safe_user(user):
    from electrocalc.auth import users
    return users.safe_user_dict(user)


def _audit(username, action, description="", status="", platform="",
           device_id="", ip_address="", connection=None, commit=True):
    from electrocalc.core import audit
    try:
        audit.log_action(
            username, action, "auth", None, description,
            status=status, platform=platform, device_id=device_id,
            ip_address=ip_address, connection=connection, commit=commit,
        )
    except audit.AuditLogError as exc:
        raise SessionError("ثبت رویداد احراز هویت ناموفق بود.") from exc


def get_device_identity():
    """شناسه پایدار دستگاه ویندوز؛ بدون وابستگی به نام کاربر ویندوز."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT value FROM app_settings WHERE key = 'client_device_id'"
        ).fetchone()
        if row and row["value"]:
            return row["value"]
        value = str(uuid.uuid4())
        conn.execute(
            "INSERT OR REPLACE INTO app_settings (key, value, updated_at) "
            "VALUES ('client_device_id', ?, ?)",
            (value, _now()),
        )
        conn.commit()
        return value
    finally:
        conn.close()


def _register_device(conn, user, platform, device_id, device_name):
    """ثبت/به‌روزرسانی دستگاه؛ در حالت محدود، دستگاه جدید pending است."""
    device_id = str(device_id or "").strip()
    if not device_id:
        device_id = f"unknown-{platform}-{secrets.token_hex(4)}"
    device_name = str(device_name or "").strip() or device_id[:24]
    now = _now()
    row = conn.execute(
        "SELECT * FROM user_devices WHERE username = ? AND platform = ? "
        "AND device_id = ?",
        (user["username"], platform, device_id),
    ).fetchone()
    restriction = bool(int(user["device_restriction"] or 0))
    if row:
        if row["status"] == "blocked":
            raise SessionError("این دستگاه توسط مدیر مسدود شده است.")
        status = row["status"]
        if status == "pending" and not restriction:
            status = "allowed"
        conn.execute(
            "UPDATE user_devices SET device_name = COALESCE(NULLIF(?, ''), "
            "device_name), status = ?, last_seen = ? WHERE id = ?",
            (device_name, status, now, row["id"]),
        )
        if status != "allowed":
            raise SessionError(
                "این دستگاه هنوز توسط مدیر تأیید نشده است."
            )
        return device_id

    status = "pending" if restriction else "allowed"
    conn.execute("""
        INSERT INTO user_devices
            (username, platform, device_id, device_name, status,
             first_seen, last_seen)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (user["username"], platform, device_id, device_name,
          status, now, now))
    if status != "allowed":
        _audit(user["username"], "device_pending",
               f"دستگاه جدید در انتظار تأیید: {device_name}",
               platform=platform, device_id=device_id,
               connection=conn, commit=False)
        conn.commit()
        raise SessionError(
            "این دستگاه جدید است و باید توسط مدیر تأیید شود."
        )
    return device_id


def start_login(username, password, platform="windows", device_id="",
                device_name="", ip_address=""):
    """ورود کامل: رمز، وضعیت، پلتفرم، دستگاه و مجوز ورود."""
    from electrocalc.auth import users
    username = (username or "").strip()
    platform = (platform or "").strip().lower()
    if platform not in catalog.PLATFORMS:
        raise SessionError("پلتفرم ورود نامعتبر است.")
    if not username or not password:
        raise SessionError("نام کاربری و رمز عبور الزامی است.")

    conn = get_connection()
    try:
        user = _user_row_by_username(conn, username)
    finally:
        conn.close()

    generic_error = "نام کاربری یا رمز عبور نادرست است."
    if not user:
        _audit(username, "login_failed", "نام کاربری ناشناس",
               status="failed", platform=platform, ip_address=ip_address)
        raise SessionError(generic_error)

    remaining = users.is_temporarily_locked(user)
    if remaining:
        _audit(username, "login_blocked",
               f"حساب موقتاً قفل است ({remaining} ثانیه)",
               status="blocked", platform=platform, ip_address=ip_address)
        raise SessionError(
            f"تلاش‌های ناموفق زیاد بوده است؛ {remaining} ثانیه صبر کنید."
        )

    if not users.active_status(user):
        _audit(username, "login_blocked",
               "ورود به حساب غیرفعال/مسدود",
               status="blocked", platform=platform, ip_address=ip_address)
        raise SessionError("این حساب غیرفعال یا مسدود است.")

    if not users.platform_allowed(user, platform):
        _audit(username, "login_platform_denied",
               f"ورود از پلتفرم غیرمجاز: {platform}",
               status="blocked", platform=platform, ip_address=ip_address)
        raise SessionError(
            f"ورود از نسخه {catalog.PLATFORM_LABELS.get(platform, platform)} "
            "برای این حساب مجاز نیست."
        )

    if not users.verify_password(user["password_hash"], password):
        users.record_failed_login(username, platform, ip_address)
        raise SessionError(generic_error)

    if users.needs_rehash(user["password_hash"]):
        users._upgrade_password_hash(username, password)
        user = users.get_user(username)

    if not permissions.has_permission(user, "app.login"):
        _audit(username, "login_permission_denied",
               "مجوز ورود به برنامه لغو شده است.",
               status="blocked", platform=platform, ip_address=ip_address)
        raise SessionError("مجوز ورود به برنامه برای این حساب وجود ندارد.")

    # قفل سخت‌افزاری ECACC: حساب‌های device/org فقط روی دستگاه bound
    bound = str(_col(user, "bound_device_id") or "").strip()
    if bound:
        from electrocalc.core import device_identity
        local_device = device_identity.get_device_id()
        if local_device != bound:
            _audit(username, "login_device_denied",
                   "ورود از دستگاه غیرمجاز برای حساب مقیدشده",
                   status="blocked", platform=platform,
                   ip_address=ip_address)
            raise SessionError(
                "این حساب فقط روی دستگاه فعال‌شده خود قابل ورود است.")
        if str(_col(user, "account_mode") or "") in ("device", "org"):
            conn = get_connection()
            try:
                active = conn.execute(
                    "SELECT 1 FROM account_device_activations "
                    "WHERE username = ? AND device_id = ? "
                    "AND status = 'active' LIMIT 1",
                    (username, local_device)).fetchone()
            finally:
                conn.close()
            if not active:
                _audit(username, "login_device_denied",
                       "فعال‌سازی دستگاه برای این حساب لغو شده است",
                       status="blocked", platform=platform,
                       ip_address=ip_address)
                raise SessionError(
                    "فعال‌سازی این دستگاه برای حساب لغو شده است؛ "
                    "از مدیر بخواهید فایل جدید صادر کند.")
        # نشست روی Device ID واقعی دستگاه ثبت شود تا با رکورد
        # user_devices که هنگام Import ایجاد شده (status='allowed')
        # مطابقت کند.
        device_id = local_device

    conn = get_connection()
    try:
        device_id = _register_device(
            conn, user, platform, device_id, device_name
        )
        # محدودکردن تعداد نشست‌های فعال: قدیمی‌ترین‌ها بسته می‌شوند.
        active = conn.execute(
            "SELECT id FROM user_sessions WHERE username = ? AND revoked = 0 "
            "ORDER BY id", (username,),
        ).fetchall()
        if len(active) >= MAX_SESSIONS_PER_USER:
            for row in active[:len(active) - MAX_SESSIONS_PER_USER + 1]:
                conn.execute(
                    "UPDATE user_sessions SET revoked = 1, revoked_at = ?, "
                    "revoked_by = 'system' WHERE id = ?",
                    (_now(), row["id"]),
                )
        token = secrets.token_urlsafe(32)
        token_hash = _hash_token(token)
        started = datetime.now()
        expires = started + timedelta(hours=SESSION_HOURS)
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO user_sessions
                (token_hash, username, platform, device_id, device_name,
                 ip_address, started_at, last_seen, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            token_hash, username, platform, device_id, device_name,
            str(ip_address or ""), started.isoformat(), started.isoformat(),
            expires.isoformat(),
        ))
        session_id = cur.lastrowid
        conn.execute(
            "UPDATE users SET last_login = ?, last_login_platform = ?, "
            "failed_login_count = 0, locked_until = NULL, updated_at = ? "
            "WHERE username = ?",
            (_now(), platform, _now(), username),
        )
        _audit(
            username, "login", "ورود موفق", status="success",
            platform=platform, device_id=device_id, ip_address=ip_address,
            connection=conn, commit=False,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    fresh = users.get_user(username)
    return {
        "token": token,
        "session_id": session_id,
        "expires_at": expires.isoformat(),
        "user": _safe_user(fresh),
        "permissions": sorted(permissions.get_effective_permissions(fresh)),
    }


def validate_token(token, platform=None, touch=True, revoke_on_failure=True):
    """اعتبارسنجی توکن و برگرداندن کاربر/نشست. در خطا SessionError."""
    if not token:
        raise SessionError("توکن نشست ارسال نشده است.")
    token_hash = _hash_token(token)
    conn = get_connection()
    try:
        row = conn.execute("""
            SELECT s.*, u.active AS user_active,
                   u.account_status, u.platform_windows, u.platform_android,
                   u.is_superadmin, u.role, u.username AS account_username,
                   u.password_hash, u.full_name, u.phone, u.job_title,
                   u.notes, u.avatar_path, u.permissions,
                   u.permissions_version, u.last_login,
                   u.last_login_platform, u.created_at AS user_created_at
            FROM user_sessions s
            JOIN users u ON u.username = s.username
            WHERE s.token_hash = ?
        """, (token_hash,)).fetchone()
        if not row:
            raise SessionError("نشست معتبر نیست.")
        if int(row["revoked"] or 0):
            raise SessionError("این نشست لغو شده است.")
        try:
            expires = datetime.fromisoformat(row["expires_at"])
        except (TypeError, ValueError):
            expires = datetime.now() - timedelta(seconds=1)
        if expires <= datetime.now():
            conn.execute(
                "UPDATE user_sessions SET revoked = 1, revoked_at = ?, "
                "revoked_by = 'expiry' WHERE id = ?",
                (_now(), row["id"]),
            )
            conn.commit()
            raise SessionError("نشست منقضی شده است؛ دوباره وارد شوید.")
        if not int(row["user_active"] or 0) or row["account_status"] != "active":
            raise SessionError("حساب کاربری غیرفعال یا مسدود شده است.")
        if platform and row["platform"] != platform:
            raise SessionError("پلتفرم نشست با درخواست مطابقت ندارد.")
        # مدیر اصلی از بررسی app.login و محدودیت پلتفرم معاف است تا در
        # سناریوی «مدیر تنها» یا تنظیمات پلتفرمی قدیمی، قفل بیرون نماند.
        # این استثنا عمدی و مستند است؛ برای کاربران عادی هر دو بررسی می‌شود.
        if not permissions.is_superadmin(row) and not permissions.has_permission(
            row, "app.login"
        ):
            raise SessionError("مجوز ورود به برنامه لغو شده است.")
        if not permissions.is_superadmin(row):
            column = ("platform_windows" if row["platform"] == "windows"
                      else "platform_android" if row["platform"] == "android"
                      else None)
            if not column or not int(row[column] or 0):
                raise SessionError("دسترسی این پلتفرم لغو شده است.")
        device = conn.execute(
            "SELECT status FROM user_devices WHERE username = ? AND "
            "platform = ? AND device_id = ?",
            (row["username"], row["platform"], row["device_id"]),
        ).fetchone()
        if device and device["status"] == "blocked":
            raise SessionError("این دستگاه مسدود شده است.")

        if touch:
            now = datetime.now()
            new_expiry = now + timedelta(hours=SESSION_HOURS)
            conn.execute(
                "UPDATE user_sessions SET last_seen = ?, expires_at = ? "
                "WHERE id = ?",
                (now.isoformat(), new_expiry.isoformat(), row["id"]),
            )
            conn.commit()
        session = dict(row)
        session["session_id"] = session.pop("id")
        session["username"] = session.pop("account_username")
        session["active"] = session.pop("user_active")
        session["created_at"] = session.pop("user_created_at")
        session.pop("password_hash", None)
        return {
            "session_id": session["session_id"],
            "username": session["username"],
            "platform": session["platform"],
            "device_id": session["device_id"],
            "expires_at": session["expires_at"],
            "user": _safe_user(session),
        }
    except sqlite3.Error:
        # خطای موقت/فنی دیتابیس (قفل، I/O و…) نباید نشست معتبر را revoke کند.
        raise
    except Exception:
        if revoke_on_failure:
            try:
                if "row" in locals() and row:
                    conn.execute(
                        "UPDATE user_sessions SET revoked = 1, revoked_at = ?, "
                        "revoked_by = 'validation' WHERE id = ?",
                        (_now(), row["id"]),
                    )
                    conn.commit()
            except Exception:
                pass
        raise
    finally:
        conn.close()


def _authorize_session_control(actor, username):
    """مدیریت نشست فقط با مجوز و بر روی حساب‌های قابل‌مدیریت."""
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    if str(actor["username"]) == str(username):
        return actor
    if not permissions.has_permission(actor, "users.sessions"):
        raise PermissionError("مجوز مدیریت نشست‌ها را ندارید.")
    conn = get_connection()
    try:
        target = _user_row_by_username(conn, username)
    finally:
        conn.close()
    if not target:
        raise ValueError("کاربر پیدا نشد.")
    if not permissions.can_manage_user(actor, target):
        raise PermissionError("اجازه مدیریت نشست این حساب را ندارید.")
    return actor


def _revoke_where(where_sql, params, revoked_by="system",
                  connection=None, commit=True):
    owns_connection = connection is None
    conn = connection or get_connection()
    try:
        ids = [row["id"] for row in conn.execute(
            f"SELECT id FROM user_sessions WHERE revoked = 0 AND {where_sql}",
            params,
        )]
        if not ids:
            return 0
        placeholders = ",".join("?" for _ in ids)
        conn.execute(
            f"UPDATE user_sessions SET revoked = 1, revoked_at = ?, "
            f"revoked_by = ? WHERE id IN ({placeholders})",
            [_now(), revoked_by, *ids],
        )
        if commit:
            conn.commit()
        return len(ids)
    finally:
        if owns_connection:
            conn.close()


def revoke_session(session_id, revoked_by="system", reason="", actor=None):
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT username FROM user_sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return False
    _authorize_session_control(actor, row["username"])
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        count = _revoke_where(
            "id = ?", (session_id,), revoked_by=actor["username"],
            connection=conn, commit=False,
        )
        if count:
            _audit(
                actor["username"], "session_revoke",
                reason or f"لغو نشست {session_id}", status="success",
                connection=conn, commit=False,
            )
        conn.commit()
        return bool(count)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def revoke_user_sessions(username, revoked_by="system", reason="", actor=None,
                         connection=None, commit=True):
    from electrocalc.auth import security
    actor = _authorize_session_control(security.require_actor(actor), username)
    owns_connection = connection is None
    conn = connection or get_connection()
    try:
        if commit:
            conn.execute("BEGIN IMMEDIATE")
        count = _revoke_where(
            "username = ?", (username,), revoked_by=actor["username"],
            connection=conn, commit=False,
        )
        if count:
            _audit(
                actor["username"], "session_revoke_all",
                reason or f"لغو همه نشست‌های {username}",
                status="success", connection=conn, commit=False,
            )
        if commit:
            conn.commit()
        return count
    except Exception:
        if commit:
            conn.rollback()
        raise
    finally:
        if owns_connection:
            conn.close()


def revoke_platform_sessions(username, platform, revoked_by="system",
                             actor=None, connection=None, commit=True):
    from electrocalc.auth import security
    actor = _authorize_session_control(security.require_actor(actor), username)
    owns_connection = connection is None
    conn = connection or get_connection()
    try:
        if commit:
            conn.execute("BEGIN IMMEDIATE")
        count = _revoke_where(
            "username = ? AND platform = ?", (username, platform),
            revoked_by=actor["username"], connection=conn, commit=False,
        )
        if count:
            _audit(
                actor["username"], "session_revoke_platform",
                f"لغو نشست‌های {platform} کاربر {username}",
                status="success", platform=platform,
                connection=conn, commit=False,
            )
        if commit:
            conn.commit()
        return count
    except Exception:
        if commit:
            conn.rollback()
        raise
    finally:
        if owns_connection:
            conn.close()


def revoke_device_sessions(username, platform, device_id, revoked_by="system",
                           actor=None, connection=None, commit=True):
    from electrocalc.auth import security
    actor = _authorize_session_control(security.require_actor(actor), username)
    owns_connection = connection is None
    conn = connection or get_connection()
    try:
        if commit:
            conn.execute("BEGIN IMMEDIATE")
        count = _revoke_where(
            "username = ? AND platform = ? AND device_id = ?",
            (username, platform, device_id),
            revoked_by=actor["username"], connection=conn, commit=False,
        )
        if count:
            _audit(
                actor["username"], "session_revoke_device",
                f"لغو نشست دستگاه {device_id} کاربر {username}",
                status="success", platform=platform, device_id=device_id,
                connection=conn, commit=False,
            )
        if commit:
            conn.commit()
        return count
    except Exception:
        if commit:
            conn.rollback()
        raise
    finally:
        if owns_connection:
            conn.close()


def logout(token, username=None, platform=""):
    if not token:
        return False
    token_hash = _hash_token(token)
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, username, platform FROM user_sessions "
            "WHERE token_hash = ? AND revoked = 0",
            (token_hash,),
        ).fetchone()
        if not row:
            return False
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE user_sessions SET revoked = 1, revoked_at = ?, "
            "revoked_by = 'logout' WHERE id = ?",
            (_now(), row["id"]),
        )
        _audit(
            username or row["username"], "logout", "خروج از حساب",
            status="success", platform=platform or row["platform"],
            connection=conn, commit=False,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return True


def _active_now(value):
    try:
        return datetime.fromisoformat(value) > datetime.now()
    except (TypeError, ValueError):
        return False


def list_sessions(username=None, active_only=True, platform=None):
    from electrocalc.auth import security
    actor = security.require_actor()
    username = username or actor["username"]
    _authorize_session_control(actor, username)
    conn = get_connection()
    try:
        where = []
        params = []
        if username:
            where.append("s.username = ?")
            params.append(username)
        if platform:
            where.append("s.platform = ?")
            params.append(platform)
        if active_only:
            where.append("s.revoked = 0")
        where_sql = (" WHERE " + " AND ".join(where)) if where else ""
        rows = conn.execute(f"""
            SELECT s.*, u.full_name
            FROM user_sessions s
            LEFT JOIN users u ON u.username = s.username
            {where_sql}
            ORDER BY s.id DESC
        """, params).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["is_active"] = (
                not int(item["revoked"] or 0) and _active_now(item["expires_at"])
            )
            if active_only and not item["is_active"]:
                continue
            result.append(item)
        return result
    finally:
        conn.close()


def active_session_count(username=None):
    return len(list_sessions(username=username, active_only=True))

def list_devices(username=None):
    from electrocalc.auth import security
    actor = security.require_actor()
    username = username or actor["username"]
    _authorize_session_control(actor, username)
    conn = get_connection()
    try:
        if username:
            rows = conn.execute(
                "SELECT * FROM user_devices WHERE username = ? "
                "ORDER BY last_seen DESC", (username,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM user_devices ORDER BY last_seen DESC"
            ).fetchall()
        return list(rows)
    finally:
        conn.close()


def set_device_status(actor, device_row_id, status, device_name=None):
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    if status not in ("allowed", "blocked", "pending"):
        raise ValueError("وضعیت دستگاه نامعتبر است.")
    if not permissions.has_permission(actor, "users.sessions"):
        raise PermissionError("مجوز مدیریت دستگاه‌ها را ندارید.")
    conn = get_connection()
    try:
        device = conn.execute(
            "SELECT * FROM user_devices WHERE id = ?", (device_row_id,)
        ).fetchone()
        if not device:
            raise ValueError("دستگاه پیدا نشد.")
        target = conn.execute(
            "SELECT * FROM users WHERE username = ?", (device["username"],)
        ).fetchone()
        if not permissions.can_manage_user(actor, target):
            raise PermissionError("اجازه مدیریت دستگاه این کاربر را ندارید.")
        assignments = ["status = ?", "approved_by = ?"]
        params = [status, actor["username"]]
        if device_name:
            assignments.insert(0, "device_name = ?")
            params.insert(0, device_name)
        conn.execute(
            f"UPDATE user_devices SET {', '.join(assignments)} WHERE id = ?",
            [*params, device_row_id],
        )
        conn.commit()
    finally:
        conn.close()
    if status == "blocked":
        revoke_device_sessions(
            device["username"], device["platform"], device["device_id"],
            revoked_by=actor["username"], actor=actor,
        )
    _audit(actor["username"], "device_status",
           f"وضعیت دستگاه {device['device_id']} به {status} تغییر کرد",
           platform=device["platform"], device_id=device["device_id"])
    return True


def cleanup_expired(days=30):
    cutoff = (datetime.now() - timedelta(days=days)).isoformat()
    conn = get_connection()
    try:
        cur = conn.execute(
            "UPDATE user_sessions SET revoked = 1, revoked_at = ?, "
            "revoked_by = 'cleanup' WHERE revoked = 0 AND expires_at < ?",
            (_now(), cutoff),
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()
