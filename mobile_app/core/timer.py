"""تایمر خودکار کارکرد و تبدیل نشست به ساعت کار."""

import sqlite3
from datetime import datetime, timezone


def start_timer_session(conn: sqlite3.Connection, username: str, project_id: int | None = None) -> int:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    # Stop existing active session
    conn.execute("UPDATE active_sessions SET is_active = 0 WHERE username = ?", (username,))
    cur = conn.execute(
        "INSERT INTO active_sessions (username, project_id, login_at, last_ping, is_active) VALUES (?, ?, ?, ?, 1)",
        (username, project_id, now, now),
    )
    conn.commit()
    return int(cur.lastrowid)


def get_active_session(conn: sqlite3.Connection, username: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM active_sessions WHERE username = ? AND is_active = 1 ORDER BY id DESC LIMIT 1",
        (username,),
    ).fetchone()
    return dict(row) if row else None


def update_timer_ping(conn: sqlite3.Connection, session_id: int):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute("UPDATE active_sessions SET last_ping = ? WHERE id = ?", (now, session_id))
    conn.commit()


def stop_timer_session(conn: sqlite3.Connection, username: str, create_timesheet: bool = True) -> float:
    sess = get_active_session(conn, username)
    if not sess:
        return 0.0

    now_dt = datetime.now(timezone.utc)
    start_dt = datetime.fromisoformat(sess["login_at"].replace("Z", "+00:00"))
    duration_seconds = max(0.0, (now_dt - start_dt).total_seconds())
    hours = round(duration_seconds / 3600.0, 2)

    conn.execute("UPDATE active_sessions SET is_active = 0 WHERE id = ?", (sess["id"],))

    if create_timesheet and hours > 0.01:
        work_date = now_dt.strftime("%Y-%m-%d")
        start_time = start_dt.strftime("%H:%M")
        end_time = now_dt.strftime("%H:%M")
        conn.execute(
            "INSERT INTO timesheets (username, project_id, work_date, start_time, end_time, hours, description, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)",
            (username, sess.get("project_id"), work_date, start_time, end_time, hours, "ثبت خودکار از تایمر نشست", now_dt.isoformat(timespec="seconds")),
        )

    conn.commit()
    return hours
