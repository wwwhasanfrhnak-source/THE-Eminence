"""منطق مدیریت پروژه‌ها + اعضای پروژه."""

from datetime import datetime
from electrocalc.auth import security
from electrocalc.data.database import get_connection


STATUS_FA = {
    "planning": "در برنامه‌ریزی",
    "in_progress": "در حال انجام",
    "paused": "متوقف",
    "done": "تمام شده",
    "cancelled": "لغو شده",
}


# ==================== پروژه‌ها ====================
def create_project(name, customer="", address="", description="",
                   status="in_progress", start_date="", end_date="",
                   created_by=""):
    security.require("projects.create")
    if not name.strip():
        raise ValueError("نام پروژه الزامی است.")
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO projects
            (name, customer, address, description, status,
             start_date, end_date, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (name.strip(), customer, address, description, status,
              start_date, end_date, created_by, datetime.now().isoformat()))
        conn.commit()
        pid = cur.lastrowid
        security.audit("create", "project", pid,
                       f"ایجاد پروژه {name.strip()}")
        return pid
    finally:
        conn.close()


def list_projects(search=""):
    """همه پروژه‌ها (برای admin)."""
    security.require("projects.view")
    conn = get_connection()
    cur = conn.cursor()
    if search:
        cur.execute("""
            SELECT * FROM projects
            WHERE name LIKE ? OR customer LIKE ?
            ORDER BY id DESC
        """, (f"%{search}%", f"%{search}%"))
    else:
        cur.execute("SELECT * FROM projects ORDER BY id DESC")
    rows = cur.fetchall()
    conn.close()
    return list(rows)


def list_projects_for_user(username, search=""):
    """پروژه‌هایی که کاربر ساخته یا عضوشه."""
    security.require("projects.view")
    conn = get_connection()
    cur = conn.cursor()
    query = """
        SELECT DISTINCT p.* FROM projects p
        LEFT JOIN project_members m ON m.project_id = p.id
        WHERE (p.created_by = ? OR m.username = ?)
    """
    params = [username, username]
    if search:
        query += " AND (p.name LIKE ? OR p.customer LIKE ?)"
        params += [f"%{search}%", f"%{search}%"]
    query += " ORDER BY p.id DESC"
    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()
    return list(rows)


def get_project(pid):
    security.require("projects.view")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    row = cur.fetchone()
    conn.close()
    return row


def update_project(pid, name, customer="", address="", description="",
                   status="in_progress", start_date="", end_date=""):
    security.require("projects.edit")
    if not name.strip():
        raise ValueError("نام پروژه الزامی است.")
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            UPDATE projects
            SET name = ?, customer = ?, address = ?, description = ?,
                status = ?, start_date = ?, end_date = ?
            WHERE id = ?
        """, (name.strip(), customer, address, description, status,
              start_date, end_date, pid))
        conn.commit()
        changed = cur.rowcount > 0
        if changed:
            security.audit("update", "project", pid,
                           f"ویرایش پروژه {name.strip()}")
        return changed
    finally:
        conn.close()


def delete_project(pid):
    security.require("projects.delete")
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM project_members WHERE project_id = ?", (pid,))
        cur.execute("DELETE FROM projects WHERE id = ?", (pid,))
        conn.commit()
        changed = cur.rowcount > 0
        if changed:
            security.audit("delete", "project", pid, f"حذف پروژه {pid}")
        return changed
    finally:
        conn.close()


# ==================== اعضای پروژه ====================
def get_members(project_id):
    """لیست usernames اعضای یه پروژه."""
    security.require("projects.view")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT username FROM project_members
        WHERE project_id = ?
        ORDER BY username
    """, (project_id,))
    rows = cur.fetchall()
    conn.close()
    return [r["username"] for r in rows]


def set_members(project_id, usernames):
    """جایگزین کل اعضا."""
    security.require("projects.members")
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM project_members WHERE project_id = ?",
                    (project_id,))
        for u in usernames:
            cur.execute("""
                INSERT INTO project_members (project_id, username, added_at)
                VALUES (?, ?, ?)
            """, (project_id, u, datetime.now().isoformat()))
        conn.commit()
        security.audit("update", "project", project_id,
                       "به‌روزرسانی اعضای پروژه")
    finally:
        conn.close()


def add_member(project_id, username):
    security.require("projects.members")
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT OR IGNORE INTO project_members
            (project_id, username, added_at) VALUES (?, ?, ?)
        """, (project_id, username, datetime.now().isoformat()))
        conn.commit()
        security.audit("update", "project", project_id,
                       f"افزودن عضو {username}")
    finally:
        conn.close()


def remove_member(project_id, username):
    security.require("projects.members")
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            DELETE FROM project_members
            WHERE project_id = ? AND username = ?
        """, (project_id, username))
        conn.commit()
        security.audit("update", "project", project_id,
                       f"حذف عضو {username}")
    finally:
        conn.close()


def count_members(project_id):
    security.require("projects.view")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS c FROM project_members WHERE project_id = ?",
                (project_id,))
    row = cur.fetchone()
    conn.close()
    return row["c"] if row else 0


def get_active_users():
    """لیست کاربران فعال برای انتخاب اعضا."""
    security.require("projects.view")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT username, full_name, role FROM users
        WHERE active = 1
        ORDER BY username
    """)
    rows = cur.fetchall()
    conn.close()
    return list(rows)