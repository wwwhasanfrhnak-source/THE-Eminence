"""سیستم اعلان‌ها."""

from datetime import datetime

from electrocalc.auth import security
from electrocalc.data.database import get_connection


CATEGORIES = {
    "info": "ℹ️ اطلاع",
    "success": "✅ موفق",
    "warning": "⚠️ هشدار",
    "danger": "❌ خطا",
    "report": "📝 گزارش",
    "expense": "💰 هزینه",
    "approval": "✅ تأیید",
    "message": "💬 پیام",
    "project": "📁 پروژه",
    "stock": "📦 انبار",
}


def create_notification(username, title, message="",
                        category="info", link_to=""):
    """ثبت اعلان برای یه کاربر."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO notifications
            (username, title, message, category, link_to, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (username, title, message, category, link_to,
              datetime.now().isoformat()))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def notify_admins(title, message="", category="info", link_to="",
                  permission=None):
    """ثبت اعلان برای مدیران.

    اگر ``permission`` داده شود، فقط کاربران فعالی که آن مجوز را دارند
    (شامل مدیر اصلی) اعلان می‌گیرند؛ در غیر این صورت مدیران ارشد سیستم.
    """
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT username, role, permissions, permissions_version, "
        "is_superadmin FROM users WHERE active = 1"
    )
    rows = cur.fetchall()
    conn.close()

    targets = []
    if permission:
        from electrocalc.auth import permissions as perm_module
        targets = [
            r["username"] for r in rows
            if perm_module.has_permission(r, permission)
        ]
    else:
        targets = [
            r["username"] for r in rows
            if str(r["role"] or "") == "admin"
        ]

    for a in targets:
        create_notification(a, title, message, category, link_to)


def notify_all(title, message="", category="info", link_to=""):
    """ثبت اعلان برای همه کاربران فعال."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT username FROM users WHERE active=1")
    users = [r["username"] for r in cur.fetchall()]
    conn.close()

    for u in users:
        create_notification(u, title, message, category, link_to)


def _require_owner(username):
    actor = security.actor_username()
    if actor and username and str(username) != actor:
        raise PermissionError("دسترسی به اعلان‌های کاربر دیگر مجاز نیست.")


def list_notifications(username, only_unread=False, limit=50):
    """لیست اعلان‌های یه کاربر."""
    security.require("notifications.view")
    _require_owner(username)
    conn = get_connection()
    cur = conn.cursor()
    if only_unread:
        cur.execute("""
            SELECT * FROM notifications
            WHERE username = ? AND is_read = 0
            ORDER BY id DESC LIMIT ?
        """, (username, limit))
    else:
        cur.execute("""
            SELECT * FROM notifications
            WHERE username = ?
            ORDER BY id DESC LIMIT ?
        """, (username, limit))
    rows = cur.fetchall()
    conn.close()
    return list(rows)


def count_unread(username):
    """تعداد اعلان‌های خوانده‌نشده."""
    security.require("notifications.view")
    _require_owner(username)
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*) AS c FROM notifications
        WHERE username = ? AND is_read = 0
    """, (username,))
    row = cur.fetchone()
    conn.close()
    return row["c"] if row else 0


def mark_read(notif_id):
    security.require("notifications.view")
    conn = get_connection()
    cur = conn.cursor()
    actor = security.actor_username()
    if actor:
        cur.execute("SELECT username FROM notifications WHERE id = ?",
                    (notif_id,))
        row = cur.fetchone()
        if row and row["username"] != actor:
            conn.close()
            raise PermissionError("دسترسی به اعلان کاربر دیگر مجاز نیست.")
    cur.execute("UPDATE notifications SET is_read = 1 WHERE id = ?",
                (notif_id,))
    conn.commit()
    conn.close()


def mark_all_read(username):
    security.require("notifications.view")
    _require_owner(username)
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        UPDATE notifications SET is_read = 1 WHERE username = ?
    """, (username,))
    conn.commit()
    conn.close()


def delete_notification(notif_id):
    security.require("notifications.view")
    conn = get_connection()
    cur = conn.cursor()
    actor = security.actor_username()
    if actor:
        cur.execute("SELECT username FROM notifications WHERE id = ?",
                    (notif_id,))
        row = cur.fetchone()
        if row and row["username"] != actor:
            conn.close()
            raise PermissionError("دسترسی به اعلان کاربر دیگر مجاز نیست.")
    cur.execute("DELETE FROM notifications WHERE id = ?", (notif_id,))
    conn.commit()
    conn.close()


def clear_all(username):
    security.require("notifications.view")
    _require_owner(username)
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM notifications WHERE username = ?", (username,))
    conn.commit()
    conn.close()