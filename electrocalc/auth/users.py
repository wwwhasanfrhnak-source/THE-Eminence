"""مدیریت حساب‌های کاربری، وضعیت، پلتفرم و اطلاعات پروفایل."""

from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime

import bcrypt

from electrocalc.auth import catalog, permissions
from electrocalc.data.database import get_connection

_BCRYPT_PREFIXES = ("$2a$", "$2b$", "$2y$")
_PBKDF2_PREFIX = "pbkdf2_sha256"
_PBKDF2_MAX_ROUNDS = 2_000_000
_USERNAME_RE = re.compile(r"^[^\s]{3,64}$")
_PLATFORM_COLUMNS = {
    "windows": "platform_windows",
    "android": "platform_android",
}


def _now():
    return datetime.now().isoformat()


def hash_password(password: str) -> str:
    """هش امن رمز عبور با bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _verify_pbkdf2_sha256(password: str, stored_hash: str) -> bool:
    """بررسی هش قدیمی pbkdf2_sha256$<rounds>$<salt_hex>$<digest_hex>."""
    try:
        _, rounds_text, salt_hex, digest_hex = stored_hash.split("$", 3)
        rounds = int(rounds_text)
        if rounds <= 0 or rounds > _PBKDF2_MAX_ROUNDS:
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, rounds
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def verify_password(stored_hash: str, password: str) -> bool:
    """بررسی رمز؛ هش‌های قدیمی PBKDF2 و SHA-256 برای مهاجرت پذیرفته می‌شوند."""
    if not stored_hash:
        return False
    if stored_hash.startswith(_BCRYPT_PREFIXES):
        try:
            return bcrypt.checkpw(password.encode("utf-8"),
                                  stored_hash.encode("utf-8"))
        except (ValueError, TypeError):
            return False
    if stored_hash.startswith(f"{_PBKDF2_PREFIX}$"):
        return _verify_pbkdf2_sha256(password, stored_hash)
    try:
        legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
        # compare_digest روی str فقط ASCII می‌پذیرد؛ هش خراب/دست‌کاری‌شده
        # نباید TypeError بدهد و ورود را بشکند.
        return hmac.compare_digest(str(stored_hash), legacy)
    except (TypeError, ValueError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    return not stored_hash.startswith(_BCRYPT_PREFIXES)


def _upgrade_password_hash(username, password):
    """Upgrade a verified legacy hash without treating it as a password change."""
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? "
            "WHERE username = ?",
            (hash_password(password), _now(), username),
        )
        conn.commit()
    finally:
        conn.close()


def _validate_password(password):
    if not password or len(password) < 6:
        raise ValueError("رمز عبور باید حداقل ۶ کاراکتر باشد.")


def _validate_username(username):
    username = (username or "").strip()
    if not username:
        raise ValueError("نام کاربری الزامی است.")
    if not _USERNAME_RE.match(username):
        raise ValueError(
            "نام کاربری باید بین ۳ تا ۶۴ کاراکتر و بدون فاصله باشد."
        )
    return username


def _normalize_platforms(platform_windows=True, platform_android=True):
    return int(bool(platform_windows)), int(bool(platform_android))


def _status_to_active(status):
    return 1 if status == "active" else 0


def safe_user_dict(user):
    """خروجی امن برای UI/API؛ هرگز هش رمز را برنمی‌گرداند."""
    if not user:
        return None
    data = dict(user)
    data.pop("password_hash", None)
    data["permissions_effective"] = sorted(
        permissions.get_effective_permissions(user)
    )
    return data


def create_user(username: str, password: str, full_name: str = "",
                role: str = "engineer", phone: str = "",
                job_title: str = "", notes: str = "",
                platform_windows: bool = True, platform_android: bool = True,
                permissions_list=None) -> int:
    """ساخت کاربر از مسیر داخلی/سازگاری.

    عملیات پنل مدیریت باید از ``create_managed_user`` استفاده کند تا مجوز
    مدیر بررسی و Audit ثبت شود.
    """
    username = _validate_username(username)
    _validate_password(password)
    from electrocalc.auth import security
    actor = security.require_actor()
    if not permissions.has_permission(actor, "users.create"):
        raise PermissionError("مجوز ایجاد حساب را ندارید.")
    if role == "admin" and not permissions.is_superadmin(actor):
        raise PermissionError("فقط مدیر اصلی می‌تواند حساب مدیر بسازد.")

    pw, android = _normalize_platforms(platform_windows, platform_android)
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        now = _now()
        cur = conn.execute("""
            INSERT INTO users
                (username, password_hash, full_name, role, phone, active,
                 account_status, job_title, notes, platform_windows,
                 platform_android, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 1, 'active', ?, ?, ?, ?, ?, ?)
        """, (username, hash_password(password), full_name, role, phone,
              job_title, notes, pw, android, now, now))
        user_id = cur.lastrowid
        if permissions_list is None:
            permissions_list = permissions.DEFAULTS.get(role, [])
        _assign_initial_permissions(
            actor, username, permissions_list, connection=conn
        )
        from electrocalc.core import audit
        audit.log_action(
            actor["username"], "user_create", "user", user_id,
            f"ایجاد حساب {username}", connection=conn, commit=False,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return user_id


def _assign_initial_permissions(actor, username, permissions_list,
                                connection=None):
    """مجوز اولیه؛ سازنده بدون مجوز تغییر مجوز فقط زیرمجموعه اختیارات خود را می‌دهد."""
    if permissions.has_permission(actor, "users.permissions"):
        return permissions.set_permissions_managed(
            actor, username, permissions_list, connection=connection,
            commit=connection is None,
        )
    allowed = permissions.expand_permissions(permissions_list)
    allowed &= permissions.get_effective_permissions(actor)
    allowed -= catalog.SUPERADMIN_ONLY_PERMISSIONS
    return permissions._write_user_permissions(
        username, allowed, granted_by=str(actor["username"]),
        connection=connection, commit=connection is None,
    )


def create_first_admin(username: str, password: str, full_name: str = "") -> int:
    """Create the user-chosen first superadmin only in an empty database."""
    username = _validate_username(username)
    if not password or len(password) < 8:
        raise ValueError("رمز عبور مدیر اولیه باید حداقل ۸ کاراکتر باشد.")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            raise PermissionError(
                "ساخت مدیر اولیه فقط برای پایگاه داده بدون کاربر مجاز است."
            )

        now = _now()
        cursor = conn.execute(
            """
            INSERT INTO users
                (username, password_hash, full_name, role, active,
                 account_status, platform_windows, platform_android,
                 is_superadmin, permissions_version, created_at, updated_at)
            VALUES (?, ?, ?, 'admin', 1, 'active', 1, 0, 1, 1, ?, ?)
            """,
            (username, hash_password(password), full_name.strip(), now, now),
        )
        user_id = cursor.lastrowid
        conn.execute(
            """
            INSERT INTO audit_log
                (username, action, object_type, object_id, description,
                 platform, status, created_at)
            VALUES (?, 'first_admin_created', 'user', ?, ?, 'windows',
                    'success', ?)
            """,
            (username, user_id, "ایجاد مدیر اولیه", now),
        )
        conn.commit()
        return user_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def create_managed_user(actor, username, password, full_name="", role="engineer",
                        phone="", job_title="", notes="",
                        platform_windows=True, platform_android=True,
                        account_status="active", device_restriction=False,
                        permissions_list=None):
    """ساخت حساب با کنترل مجوز مدیر و امکان تعیین همه گزینه‌ها."""
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    if not permissions.has_permission(actor, "users.create"):
        raise PermissionError("مجوز ایجاد حساب را ندارید.")
    if role == "admin" and not permissions.is_superadmin(actor):
        raise PermissionError("فقط مدیر اصلی می‌تواند حساب مدیر بسازد.")
    if account_status not in catalog.ACCOUNT_STATUSES:
        raise ValueError("وضعیت حساب نامعتبر است.")
    if account_status == "active" and not (platform_windows or platform_android):
        raise ValueError("حداقل یک پلتفرم باید برای حساب فعال باشد.")

    username = _validate_username(username)
    _validate_password(password)
    pw, android = _normalize_platforms(platform_windows, platform_android)
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        now = _now()
        cur = conn.execute("""
            INSERT INTO users
                (username, password_hash, full_name, role, phone, active,
                 account_status, job_title, notes, platform_windows,
                 platform_android, device_restriction, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            username, hash_password(password), full_name, role, phone,
            _status_to_active(account_status), account_status, job_title,
            notes, pw, android, int(bool(device_restriction)), now, now,
        ))
        user_id = cur.lastrowid
        if permissions_list is None:
            permissions_list = permissions.ROLE_MIGRATION_DEFAULTS.get(role, [])
        _assign_initial_permissions(
            actor, username, permissions_list, connection=conn
        )
        from electrocalc.core import audit
        audit.log_action(
            actor["username"], "user_create", "user", user_id,
            f"ایجاد حساب {username}",
            new_value=f"role={role}, windows={pw}, android={android}",
            connection=conn, commit=False,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return user_id


def get_user(username: str):
    """گرفتن کاربر با نام کاربری."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM users WHERE username = ?", (username,))
        return cur.fetchone()
    finally:
        conn.close()


def get_user_by_id(user_id):
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    finally:
        conn.close()


def list_users(search="", status=None, platform=None, include_archived=False):
    """فهرست کاربران با جستجو و فیلتر وضعیت/پلتفرم."""
    from electrocalc.auth import security
    security.require("users.view")
    conn = get_connection()
    try:
        where = []
        params = []
        if search:
            where.append(
                "(u.username LIKE ? OR u.full_name LIKE ? OR u.phone LIKE ? "
                "OR u.job_title LIKE ?)"
            )
            value = f"%{search.strip()}%"
            params.extend([value, value, value, value])
        if status:
            where.append("u.account_status = ?")
            params.append(status)
        elif not include_archived:
            where.append("u.account_status NOT IN ('archived', 'deleted')")
        if platform in _PLATFORM_COLUMNS:
            where.append(f"u.{_PLATFORM_COLUMNS[platform]} = 1")
        where_sql = (" WHERE " + " AND ".join(where)) if where else ""
        return list(conn.execute(f"""
            SELECT u.*,
                   (SELECT COUNT(*) FROM user_sessions s
                    WHERE s.username = u.username AND s.revoked = 0
                      AND datetime(s.expires_at) > datetime('now'))
                   AS active_sessions
            FROM users u
            {where_sql}
            ORDER BY u.id
        """, params).fetchall())
    finally:
        conn.close()


def get_active_users(platform=None, include_all_platforms=False):
    """کاربران قابل نمایش/ورود؛ پلتفرم در صورت تعیین بررسی می‌شود."""
    conn = get_connection()
    try:
        where = ["active = 1", "account_status = 'active'"]
        params = []
        if platform in _PLATFORM_COLUMNS and not include_all_platforms:
            where.append(f"{_PLATFORM_COLUMNS[platform]} = 1")
        return list(conn.execute(
            "SELECT * FROM users WHERE " + " AND ".join(where)
            + " ORDER BY username",
            params,
        ).fetchall())
    finally:
        conn.close()


def get_active_users_for_platform(platform):
    return get_active_users(platform=platform)


def platform_allowed(user, platform):
    if platform not in _PLATFORM_COLUMNS:
        return False
    try:
        return bool(int(user[_PLATFORM_COLUMNS[platform]] or 0))
    except (KeyError, IndexError, TypeError, ValueError):
        return False


def active_status(user):
    try:
        return bool(int(user["active"] or 0)) and (
            user["account_status"] in (None, "", "active")
        )
    except (KeyError, IndexError, TypeError, ValueError):
        return False


def login(username: str, password: str, platform=None):
    """احراز هویت پایه؛ بررسی پلتفرم در لایه نشست انجام می‌شود."""
    from electrocalc.auth import security
    security.clear_reauthentication()
    user = get_user(username)
    if not user or not active_status(user):
        return None
    if platform and not platform_allowed(user, platform):
        return None

    stored_hash = user["password_hash"]
    if not verify_password(stored_hash, password):
        return None

    if needs_rehash(stored_hash):
        _upgrade_password_hash(user["username"], password)
        user = get_user(username)

    security.mark_reauthenticated(user["username"])
    return user


def change_password(username: str, new_password: str, actor=None,
                    require_old=None, old_password=None):
    """تغییر رمز؛ خود کاربر یا دارنده مجوز ویرایش حساب."""
    _validate_password(new_password)
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    target = get_user(username)
    if not target:
        return False
    if str(actor["username"]) != str(username):
        if not permissions.has_permission(actor, "users.edit"):
            raise PermissionError("مجوز تغییر رمز این کاربر را ندارید.")
        if not permissions.has_permission(actor, "users.sessions"):
            raise PermissionError("مجوز لغو نشست‌های این کاربر را ندارید.")
        if not permissions.can_manage_user(actor, target):
            raise PermissionError("اجازه تغییر رمز این حساب را ندارید.")
    else:
        verified = (
            verify_password(target["password_hash"], old_password)
            if old_password is not None
            else security.consume_reauthentication(username)
        )
        if not verified:
            raise PermissionError("برای تغییر رمز، رمز فعلی را دوباره تأیید کنید.")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? "
            "WHERE username = ?",
            (hash_password(new_password), _now(), username),
        )
        changed = cur.rowcount > 0
        if changed:
            revoke_user_sessions(
                username, by=actor["username"], reason="password_change",
                actor=actor, connection=conn, commit=False,
            )
            from electrocalc.core import audit
            audit.log_action(
                actor["username"], "password_change", "user", username,
                "تغییر رمز عبور", connection=conn, commit=False,
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return changed


def update_profile(username, full_name=None, phone=None, job_title=None,
                   notes=None, actor=None):
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    target = get_user(username)
    if not target:
        raise ValueError("کاربر پیدا نشد.")
    if str(actor["username"]) == str(username):
        if not permissions.has_permission(actor, "profile.edit"):
            raise PermissionError("مجوز ویرایش پروفایل را ندارید.")
    else:
        if not permissions.has_permission(actor, "users.edit"):
            raise PermissionError("مجوز ویرایش این حساب را ندارید.")
        if not permissions.can_manage_user(actor, target):
            raise PermissionError("اجازه تغییر این حساب را ندارید.")
    fields = {
        "full_name": full_name,
        "phone": phone,
        "job_title": job_title,
        "notes": notes,
    }
    values = {key: value for key, value in fields.items() if value is not None}
    if not values:
        return False
    old_values = {key: target[key] for key in values}
    assignments = ", ".join(f"{key} = ?" for key in values)
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            f"UPDATE users SET {assignments}, updated_at = ? WHERE username = ?",
            [*values.values(), _now(), username],
        )
        from electrocalc.core import audit
        audit.log_action(
            actor["username"], "profile_change", "user", target["id"],
            "به‌روزرسانی مشخصات حساب",
            old_value=", ".join(f"{k}={v}" for k, v in old_values.items()),
            new_value=", ".join(f"{k}={v}" for k, v in values.items()),
            connection=conn, commit=False,
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def set_avatar(username: str, avatar_path: str, actor=None) -> bool:
    """ذخیره مسیر عکس پروفایل کاربر."""
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    target = get_user(username)
    if not target:
        return False
    if str(actor["username"]) == str(username):
        if not permissions.has_permission(actor, "profile.edit"):
            raise PermissionError("مجوز ویرایش پروفایل را ندارید.")
    else:
        if not permissions.has_permission(actor, "users.edit"):
            raise PermissionError("مجوز تغییر تصویر این حساب را ندارید.")
        if not permissions.can_manage_user(actor, target):
            raise PermissionError("اجازه تغییر این حساب را ندارید.")
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE users SET avatar_path = ?, updated_at = ? WHERE username = ?",
            (avatar_path, _now(), username),
        )
        changed = cur.rowcount > 0
        if changed:
            from electrocalc.core import audit
            audit.log_action(
                actor["username"], "profile_change", "user", target["id"],
                "تغییر تصویر پروفایل", connection=conn, commit=False,
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return changed


def toggle_active(username: str, actor=None) -> bool:
    """تغییر وضعیت فعال/غیرفعال؛ مدیر اصلی قابل غیرفعال‌سازی نیست."""
    user = get_user(username)
    if not user:
        return False
    if permissions.is_superadmin(user):
        raise ValueError("حساب مدیر اصلی را نمی‌توان غیرفعال کرد.")
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    if not permissions.has_permission(actor, "users.disable"):
        raise PermissionError("مجوز تغییر وضعیت حساب را ندارید.")
    if not permissions.can_manage_user(actor, user):
        raise PermissionError("اجازه تغییر این حساب را ندارید.")
    new_status = "disabled" if user["active"] else "active"
    set_account_status(actor, username, new_status)
    return bool(new_status == "active")


def set_account_status(actor, username, status):
    """فعال/غیرفعال/مسدود/بایگانی با حفظ کامل سوابق."""
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    if status not in catalog.ACCOUNT_STATUSES:
        raise ValueError("وضعیت حساب نامعتبر است.")
    target = get_user(username)
    if not target:
        raise ValueError("کاربر پیدا نشد.")
    if permissions.is_superadmin(target):
        raise ValueError("وضعیت حساب مدیر اصلی قابل تغییر نیست.")
    if not permissions.has_permission(actor, "users.disable"):
        raise PermissionError("مجوز تغییر وضعیت حساب را ندارید.")
    if not permissions.can_manage_user(actor, target):
        raise PermissionError("اجازه تغییر این حساب را ندارید.")
    if status != "active" and not permissions.has_permission(
        actor, "users.sessions"
    ):
        raise PermissionError("مجوز لغو نشست‌های این کاربر را ندارید.")
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE users SET active = ?, account_status = ?, updated_at = ? "
            "WHERE username = ?",
            (_status_to_active(status), status, _now(), username),
        )
        if status != "active":
            revoke_user_sessions(
                username, by=actor["username"], reason=f"status_{status}",
                actor=actor, connection=conn, commit=False,
            )
        action = {
            "active": "user_enable",
            "disabled": "user_disable",
            "blocked": "user_block",
            "archived": "user_archive",
            "deleted": "user_delete",
        }[status]
        from electrocalc.core import audit
        audit.log_action(
            actor["username"], action, "user", target["id"],
            f"تغییر وضعیت {username} به {status}",
            connection=conn, commit=False,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return True


def set_status(actor, username, status):
    return set_account_status(actor, username, status)


def archive_user(actor, username):
    """بایگانی امن؛ رکوردهای ثبت‌شده کاربر هرگز حذف نمی‌شوند."""
    return set_account_status(actor, username, "archived")


def delete_user(actor, username):
    """حذف کاربر: وضعیت «حذف شده»؛ رکوردها و آمار او حفظ می‌شود."""
    return set_account_status(actor, username, "deleted")


def set_platform_access(actor, username, platform_windows,
                        platform_android, device_restriction=None):
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    target = get_user(username)
    if not target:
        raise ValueError("کاربر پیدا نشد.")
    if not permissions.has_permission(actor, "users.edit"):
        raise PermissionError("مجوز تغییر دسترسی پلتفرم را ندارید.")
    if not permissions.is_superadmin(actor) and not permissions.can_manage_user(actor, target):
        raise PermissionError("اجازه تغییر پلتفرم این حساب را ندارید.")
    if not platform_windows and not platform_android:
        raise ValueError("حداقل یک پلتفرم باید فعال باشد.")
    if (
        (target["platform_windows"] and not platform_windows
         or target["platform_android"] and not platform_android)
        and not permissions.has_permission(actor, "users.sessions")
    ):
        raise PermissionError("مجوز لغو نشست‌های این کاربر را ندارید.")
    pw, android = _normalize_platforms(platform_windows, platform_android)
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE users SET platform_windows = ?, platform_android = ?, "
            "device_restriction = COALESCE(?, device_restriction), "
            "permissions_version = COALESCE(permissions_version, 1) + 1, "
            "updated_at = ? WHERE username = ?",
            (pw, android,
             None if device_restriction is None else int(bool(device_restriction)),
             _now(), username),
        )
        if not platform_windows:
            revoke_sessions_for_platform(
                username, "windows", by=actor["username"], actor=actor,
                connection=conn, commit=False,
            )
        if not platform_android:
            revoke_sessions_for_platform(
                username, "android", by=actor["username"], actor=actor,
                connection=conn, commit=False,
            )
        from electrocalc.core import audit
        audit.log_action(
            actor["username"], "platform_change", "user", target["id"],
            f"تغییر دسترسی پلتفرم {username}",
            new_value=f"windows={pw}, android={android}",
            connection=conn, commit=False,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return True


def record_login(username, platform, ip_address=""):
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE users SET last_login = ?, last_login_platform = ?, "
            "failed_login_count = 0, locked_until = NULL, updated_at = ? "
            "WHERE username = ?",
            (_now(), platform, _now(), username),
        )
        conn.commit()
    finally:
        conn.close()


def record_failed_login(username, platform="", ip_address="", limit=5,
                        lock_minutes=5):
    """ثبت تلاش ناموفق و قفل موقت پس از تعداد مشخص."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT failed_login_count FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if row:
            count = int(row["failed_login_count"] or 0) + 1
            locked_until = None
            if count >= limit:
                from datetime import timedelta
                locked_until = (datetime.now() + timedelta(
                    minutes=lock_minutes)).isoformat()
            conn.execute(
                "UPDATE users SET failed_login_count = ?, locked_until = ?, "
                "updated_at = ? WHERE username = ?",
                (count, locked_until, _now(), username),
            )
            conn.commit()
    finally:
        conn.close()
    from electrocalc.core import audit
    audit.log_action(
        username or "(unknown)", "login_failed", "auth", None,
        "تلاش ناموفق برای ورود",
        status="failed", platform=platform, ip_address=ip_address,
    )


def is_temporarily_locked(user):
    if not user:
        return 0
    value = user["locked_until"] if "locked_until" in user.keys() else None
    if not value:
        return 0
    try:
        until = datetime.fromisoformat(value)
        remaining = int((until - datetime.now()).total_seconds())
        return max(0, remaining)
    except (ValueError, TypeError):
        return 0


def count_users(include_archived=False):
    from electrocalc.auth import security
    security.require_any(("users.view", "users.activity"))
    conn = get_connection()
    try:
        sql = "SELECT COUNT(*) AS c FROM users"
        if not include_archived:
            sql += " WHERE account_status NOT IN ('archived', 'deleted')"
        return conn.execute(sql).fetchone()["c"]
    finally:
        conn.close()


def list_user_activity(username, limit=200, search="", action=None):
    from electrocalc.auth import security
    security.require_any((
        "users.activity", "users.view", "audit.view",
    ))
    conn = get_connection()
    try:
        where = ["username = ?"]
        params = [username]
        if search:
            where.append("(description LIKE ? OR object_type LIKE ?)")
            params.extend([f"%{search}%", f"%{search}%"])
        if action:
            where.append("action = ?")
            params.append(action)
        params.append(limit)
        return list(conn.execute(
            "SELECT * FROM audit_log WHERE " + " AND ".join(where)
            + " ORDER BY id DESC LIMIT ?",
            params,
        ).fetchall())
    finally:
        conn.close()


def revoke_user_sessions(username, by="system", reason="", actor=None,
                         connection=None, commit=True):
    from electrocalc.auth import sessions
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    return sessions.revoke_user_sessions(
        username, revoked_by=actor["username"], reason=reason, actor=actor,
        connection=connection, commit=commit,
    )


def revoke_sessions_for_platform(username, platform, by="system", actor=None,
                                 connection=None, commit=True):
    from electrocalc.auth import sessions
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    return sessions.revoke_platform_sessions(
        username, platform, revoked_by=actor["username"], actor=actor,
        connection=connection, commit=commit,
    )
