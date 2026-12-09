"""ثبت فعالیت‌های کاربران (Audit Log)."""

import re
import sqlite3
from datetime import datetime

from electrocalc.data.database import get_connection

_SENSITIVE_ASSIGNMENT = re.compile(
    r"(?i)([\"']?(?:password|passwd|passphrase|token|secret|api[_-]?key|"
    r"authorization)[\"']?\s*[:=]\s*[\"']?)([^\"'\s,;}]+)"
)
_BEARER_TOKEN = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")


class AuditLogError(RuntimeError):
    """Audit persistence failed; callers must not report the event as recorded."""


def _safe_log_value(value):
    text = "" if value is None else str(value)
    text = _BEARER_TOKEN.sub("Bearer [REDACTED]", text)
    return _SENSITIVE_ASSIGNMENT.sub(r"\1[REDACTED]", text)


# اکشن‌های استاندارد
ACTIONS = {
    "login": "ورود به سیستم",
    "login_failed": "ورود ناموفق",
    "login_blocked": "ورود مسدود",
    "login_platform_denied": "ورود از پلتفرم غیرمجاز",
    "login_permission_denied": "ورود بدون مجوز",
    "logout": "خروج از سیستم",
    "create": "ساخت",
    "update": "ویرایش",
    "delete": "حذف",
    "approve": "تأیید",
    "reject": "رد",
    "password_change": "تغییر رمز",
    "user_create": "ایجاد کاربر",
    "user_disable": "غیرفعال کردن کاربر",
    "user_enable": "فعال کردن کاربر",
    "user_block": "مسدود کردن کاربر",
    "user_archive": "بایگانی کاربر",
    "user_delete": "حذف کاربر",
    "profile_change": "تغییر مشخصات",
    "platform_change": "تغییر دسترسی پلتفرم",
    "permission_change": "تغییر مجوز",
    "permission_create": "تعریف مجوز جدید",
    "session_revoke": "لغو نشست",
    "session_revoke_all": "لغو همه نشست‌های کاربر",
    "session_revoke_platform": "لغو نشست‌های پلتفرم",
    "session_revoke_device": "لغو نشست دستگاه",
    "device_pending": "دستگاه در انتظار تأیید",
    "device_status": "تغییر وضعیت دستگاه",
    "backup": "پشتیبان‌گیری",
    "restore": "بازیابی",
    "stock_in": "ورود کالا",
    "stock_out": "خروج کالا",
    "settings_change": "تغییر تنظیمات",
}


def log_action(username, action, object_type="", object_id=None,
               description="", old_value="", new_value="",
               status="", platform="", device_id="", ip_address="",
               connection=None, commit=True):
    """Persist an event, raising AuditLogError instead of hiding failures."""
    owns_connection = connection is None
    conn = connection
    try:
        if conn is None:
            conn = get_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO audit_log
            (username, action, object_type, object_id, description,
             old_value, new_value, status, platform, device_id,
             ip_address, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            _safe_log_value(username), _safe_log_value(action),
            _safe_log_value(object_type), object_id,
            _safe_log_value(description), _safe_log_value(old_value),
            _safe_log_value(new_value), _safe_log_value(status),
            _safe_log_value(platform), _safe_log_value(device_id),
            _safe_log_value(ip_address), datetime.now().isoformat(),
        ))
        if commit:
            conn.commit()
    except sqlite3.Error as exc:
        if owns_connection and conn is not None:
            conn.rollback()
        raise AuditLogError("ثبت رویداد امنیتی در پایگاه داده ناموفق بود.") from exc
    finally:
        if owns_connection and conn is not None:
            conn.close()


def list_logs(search="", username=None, action=None, limit=500,
              platform=None, status=None, date_from=None, date_to=None):
    """لیست لاگ‌ها با فیلتر."""
    from electrocalc.auth import security
    security.require("audit.view")
    conn = get_connection()
    cur = conn.cursor()
    query = "SELECT * FROM audit_log WHERE 1=1"
    params = []

    if search:
        query += (" AND (description LIKE ? OR object_type LIKE ?"
                  " OR username LIKE ? OR ip_address LIKE ?)")
        params += [f"%{search}%"] * 4
    if username:
        query += " AND username = ?"
        params.append(username)
    if action:
        query += " AND action = ?"
        params.append(action)
    if platform:
        query += " AND platform = ?"
        params.append(platform)
    if status:
        query += " AND status = ?"
        params.append(status)
    if date_from:
        query += " AND created_at >= ?"
        params.append(date_from)
    if date_to:
        query += " AND created_at <= ?"
        params.append(date_to)

    query += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()
    return list(rows)


def get_users_list():
    """لیست کاربرانی که لاگ دارن."""
    from electrocalc.auth import security
    security.require("audit.view")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT DISTINCT username FROM audit_log
        WHERE username IS NOT NULL AND username != ''
        ORDER BY username
    """)
    rows = cur.fetchall()
    conn.close()
    return [r["username"] for r in rows]


def clear_all():
    """پاک کردن همه لاگ‌ها (فقط admin)."""
    from electrocalc.auth import security
    security.require("audit.manage")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM audit_log")
    conn.commit()
    conn.close()
    security.audit("delete", "audit_log", None, "پاک کردن همه لاگ‌ها")


def delete_older_than(days=30):
    """حذف لاگ‌های قدیمی‌تر از X روز."""
    from electrocalc.auth import security
    security.require("audit.manage")
    from datetime import timedelta
    cutoff = (datetime.now() - timedelta(days=days)).isoformat()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM audit_log WHERE created_at < ?", (cutoff,))
    conn.commit()
    deleted = cur.rowcount
    conn.close()
    security.audit("delete", "audit_log", None,
                   f"حذف {deleted} لاگ قدیمی‌تر از {days} روز")
    return deleted


def count_logs():
    from electrocalc.auth import security
    security.require("audit.view")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS c FROM audit_log")
    row = cur.fetchone()
    conn.close()
    return row["c"] if row else 0