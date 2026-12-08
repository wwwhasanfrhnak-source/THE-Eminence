"""لاگ حسابرسی (Audit Log)."""

import sqlite3
from datetime import datetime, timezone


def log_action(conn: sqlite3.Connection, username: str, action: str, object_type: str = "", object_id: int = 0, description: str = ""):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        conn.execute(
            "INSERT INTO audit_log (username, action, object_type, object_id, description, platform, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (username or "system", action, object_type, object_id, description, "android", now),
        )
        conn.commit()
    except Exception:
        pass


def list_audit_logs(conn: sqlite3.Connection, limit: int = 100) -> list[dict]:
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
    except Exception:
        return []
