"""سیستم اعلان‌ها (Notification Center)."""

import sqlite3
from datetime import datetime, timezone


def add_notification(conn: sqlite3.Connection, username: str, title: str, message: str, category: str = "info", link_to: str = ""):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute(
        "INSERT INTO notifications (username, title, message, category, link_to, is_read, created_at) "
        "VALUES (?, ?, ?, ?, ?, 0, ?)",
        (username, title, message, category, link_to, now),
    )
    conn.commit()


def list_notifications(conn: sqlite3.Connection, username: str, unread_only: bool = False) -> list[dict]:
    query = "SELECT * FROM notifications WHERE username = ?"
    args = [username]
    if unread_only:
        query += " AND is_read = 0"
    query += " ORDER BY id DESC LIMIT 100"
    return [dict(r) for r in conn.execute(query, tuple(args)).fetchall()]


def mark_notifications_read(conn: sqlite3.Connection, username: str, notification_id: int = None):
    if notification_id:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE username = ? AND id = ?", (username, notification_id))
    else:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE username = ?", (username,))
    conn.commit()


def clear_notifications(conn: sqlite3.Connection, username: str):
    conn.execute("DELETE FROM notifications WHERE username = ?", (username,))
    conn.commit()
