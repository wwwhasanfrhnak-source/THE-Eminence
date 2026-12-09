"""منطق مدیریت: ساعات کار، مصالح، هزینه‌ها، فایل‌ها، پیام‌ها، تأییدها.
همراه با اعلان خودکار.
"""

import shutil
from datetime import datetime
from pathlib import Path

from electrocalc.auth import security
from electrocalc.data.database import get_connection
from electrocalc.utils.paths import uploads_dir

# پوشه آپلود
UPLOADS_DIR = uploads_dir()


# ==================== ساعات کار ====================
def _own_name(name, elevated_permission):
    """جلوگیری از ثبت به نام کاربر دیگر بدون مجوز بالاتر."""
    actor = security.actor_username()
    if actor and name and str(name) != actor:
        if not security.has(elevated_permission):
            raise PermissionError("ثبت به نام کاربر دیگر مجاز نیست.")
    return name


def create_timesheet(username, project_id, work_date, start_time, end_time,
                     hours, description=""):
    security.require("timesheets.create")
    _own_name(username, "timesheets.approve")
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO timesheets
            (username, project_id, work_date, start_time, end_time,
             hours, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (username, project_id, work_date, start_time, end_time,
              hours, description, datetime.now().isoformat()))
        conn.commit()
        tid = cur.lastrowid
    finally:
        conn.close()
    security.audit("create", "timesheet", tid,
                   f"ثبت {hours} ساعت برای {username}")
    return tid


def list_timesheets(username=None, status=None):
    security.require("timesheets.view")
    conn = get_connection()
    cur = conn.cursor()
    query = """
        SELECT t.*, p.name AS project_name
        FROM timesheets t
        LEFT JOIN projects p ON p.id = t.project_id
        WHERE 1=1
    """
    params = []
    if username:
        query += " AND t.username = ?"
        params.append(username)
    if status:
        query += " AND t.status = ?"
        params.append(status)
    query += " ORDER BY t.id DESC"
    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()
    return list(rows)


def update_timesheet(tid, project_id, work_date, start_time, end_time,
                     hours, description=""):
    security.require("timesheets.edit")
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT username FROM timesheets WHERE id = ?", (tid,))
        row = cur.fetchone()
        if not row:
            raise ValueError("ساعت کار پیدا نشد.")
        _own_name(row["username"], "timesheets.approve")
        cur.execute("""
            UPDATE timesheets
            SET project_id = ?, work_date = ?, start_time = ?, end_time = ?,
                hours = ?, description = ?
            WHERE id = ?
        """, (project_id, work_date, start_time, end_time,
              hours, description, tid))
        conn.commit()
    finally:
        conn.close()
    security.audit("update", "timesheet", tid,
                   f"ویرایش {hours} ساعت برای {row['username']}")


def delete_timesheet(tid):
    security.require("timesheets.delete")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM timesheets WHERE id = ?", (tid,))
    conn.commit()
    conn.close()
    security.audit("delete", "timesheet", tid, "حذف ساعت کار")


# ==================== مصالح ====================
def create_material(project_id, name, quantity, unit, unit_price,
                    description="", created_by="", material_date=""):
    security.require("materials.create")
    _own_name(created_by, "materials.approve")
    total = quantity * unit_price
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO materials
            (project_id, name, quantity, unit, unit_price, total_price,
             description, created_by, material_date, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (project_id, name, quantity, unit, unit_price, total,
              description, created_by, material_date,
              datetime.now().isoformat()))
        conn.commit()
        mid = cur.lastrowid
    finally:
        conn.close()

    # ✅ اعلان به مدیرها
    try:
        from electrocalc.core import notifications as notif
        notif.notify_admins(
            title="🔧 مصالح جدید ثبت شد",
            message=f"{created_by} مصالح «{name}» را ثبت کرد",
            category="info",
            permission="materials.approve",
        )
    except Exception:
        pass

    security.audit("create", "material", mid,
                   f"ثبت مصالح «{name}»")
    return mid


def list_materials(created_by=None, status=None):
    security.require("materials.view")
    conn = get_connection()
    cur = conn.cursor()
    query = """
        SELECT m.*, p.name AS project_name
        FROM materials m
        LEFT JOIN projects p ON p.id = m.project_id
        WHERE 1=1
    """
    params = []
    if created_by:
        query += " AND m.created_by = ?"
        params.append(created_by)
    if status:
        query += " AND m.status = ?"
        params.append(status)
    query += " ORDER BY m.id DESC"
    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()
    return list(rows)


def update_material(mid, project_id, name, quantity, unit, unit_price,
                    description="", material_date=""):
    security.require("materials.edit")
    total = quantity * unit_price
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT created_by FROM materials WHERE id = ?", (mid,))
        row = cur.fetchone()
        if not row:
            raise ValueError("مصالح پیدا نشد.")
        _own_name(row["created_by"], "materials.approve")
        cur.execute("""
            UPDATE materials
            SET project_id = ?, name = ?, quantity = ?, unit = ?,
                unit_price = ?, total_price = ?, description = ?,
                material_date = ?
            WHERE id = ?
        """, (project_id, name, quantity, unit, unit_price, total,
              description, material_date, mid))
        conn.commit()
    finally:
        conn.close()
    security.audit("update", "material", mid, f"ویرایش مصالح «{name}»")


def delete_material(mid):
    security.require("materials.delete")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM materials WHERE id = ?", (mid,))
    conn.commit()
    conn.close()
    security.audit("delete", "material", mid, "حذف مصالح")


# ==================== هزینه‌ها ====================
def create_expense(project_id, title, amount, category="",
                   description="", created_by="", expense_date=""):
    security.require("finance.expense.create")
    _own_name(created_by, "finance.expense.edit")
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO expenses
            (project_id, title, amount, category, description,
             created_by, expense_date, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (project_id, title, amount, category, description,
              created_by, expense_date, datetime.now().isoformat()))
        conn.commit()
        eid = cur.lastrowid
    finally:
        conn.close()

    # ✅ اعلان به مدیرها (قابل خاموش کردن از تنظیمات)
    try:
        from electrocalc.core import settings as app_settings
        if app_settings.get_setting("notify_new_expenses", "1") == "1":
            from electrocalc.core import notifications as notif
            notif.notify_admins(
                title="💰 هزینه جدید ثبت شد",
                message=f"{created_by} هزینه «{title}» را ثبت کرد",
                category="expense",
                permission="finance.reports_view",
            )
    except Exception:
        pass

    security.audit("create", "expense", eid,
                   f"ثبت هزینه «{title}» به مبلغ {amount}")
    return eid


def list_expenses(created_by=None, status=None):
    security.require("finance.view")
    conn = get_connection()
    cur = conn.cursor()
    query = """
        SELECT e.*, p.name AS project_name
        FROM expenses e
        LEFT JOIN projects p ON p.id = e.project_id
        WHERE 1=1
    """
    params = []
    if created_by:
        query += " AND e.created_by = ?"
        params.append(created_by)
    if status:
        query += " AND e.status = ?"
        params.append(status)
    query += " ORDER BY e.id DESC"
    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()
    return list(rows)


def update_expense(eid, project_id, title, amount, category="",
                   description="", expense_date=""):
    security.require("finance.expense.edit")
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT created_by FROM expenses WHERE id = ?", (eid,))
        row = cur.fetchone()
        if not row:
            raise ValueError("هزینه پیدا نشد.")
        _own_name(row["created_by"], "finance.expense.edit")
        cur.execute("""
            UPDATE expenses
            SET project_id = ?, title = ?, amount = ?, category = ?,
                description = ?, expense_date = ?
            WHERE id = ?
        """, (project_id, title, amount, category, description,
              expense_date, eid))
        conn.commit()
    finally:
        conn.close()
    security.audit("update", "expense", eid,
                   f"ویرایش هزینه «{title}» به مبلغ {amount}")


def delete_expense(eid):
    security.require("finance.expense.delete")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM expenses WHERE id = ?", (eid,))
    conn.commit()
    conn.close()
    security.audit("delete", "expense", eid, "حذف هزینه")


# ==================== فایل‌ها ====================
def create_file(project_id, title, source_path, uploaded_by="", description=""):
    security.require("files.upload")
    _own_name(uploaded_by, "files.edit")
    source = Path(source_path)
    if not source.exists():
        raise ValueError("فایل پیدا نشد.")
    ext = source.suffix
    dest_name = f"f_{datetime.now().strftime('%Y%m%d%H%M%S')}_{source.name}"
    dest = UPLOADS_DIR / dest_name
    shutil.copy(source, dest)

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO files
            (project_id, title, filepath, uploaded_by, description, uploaded_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (project_id, title, str(dest), uploaded_by, description,
              datetime.now().isoformat()))
        conn.commit()
        fid = cur.lastrowid
    finally:
        conn.close()
    security.audit("create", "file", fid, f"بارگذاری فایل «{title}»")
    return fid


def list_files(uploaded_by=None):
    security.require("files.view")
    conn = get_connection()
    cur = conn.cursor()
    query = """
        SELECT f.*, p.name AS project_name
        FROM files f
        LEFT JOIN projects p ON p.id = f.project_id
        WHERE 1=1
    """
    params = []
    if uploaded_by:
        query += " AND f.uploaded_by = ?"
        params.append(uploaded_by)
    query += " ORDER BY f.id DESC"
    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()
    return list(rows)


def delete_file(fid):
    security.require("files.delete")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT filepath FROM files WHERE id = ?", (fid,))
    row = cur.fetchone()
    if row:
        try:
            Path(row["filepath"]).unlink(missing_ok=True)
        except Exception:
            pass
    cur.execute("DELETE FROM files WHERE id = ?", (fid,))
    conn.commit()
    conn.close()
    security.audit("delete", "file", fid, "حذف فایل")


def update_file(fid, project_id=None, title=None, description=None):
    """ویرایش اطلاعات فایل (بدون تغییر مسیر فایل)."""
    security.require("files.edit")
    cur = get_connection().cursor()
    try:
        sets = []
        params = []
        if project_id is not None:
            sets.append("project_id = ?")
            params.append(project_id if project_id else None)
        if title is not None:
            sets.append("title = ?")
            params.append(title.strip())
        if description is not None:
            sets.append("description = ?")
            params.append(description.strip())
        if not sets:
            return
        params.append(fid)
        cur.execute(
            f"UPDATE files SET {', '.join(sets)} WHERE id = ?", params)
        cur.connection.commit()
    finally:
        cur.close()
    security.audit("update", "file", fid, "ویرایش اطلاعات فایل")


# ==================== پیام‌ها ====================
def create_message(sender, receiver, subject, body):
    security.require("messages.send")
    _own_name(sender, "users.view")
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO messages
            (sender, receiver, subject, body, sent_at)
            VALUES (?, ?, ?, ?, ?)
        """, (sender, receiver, subject, body,
              datetime.now().isoformat()))
        conn.commit()
        mid = cur.lastrowid
    finally:
        conn.close()

    # ✅ اعلان به گیرنده
    try:
        from electrocalc.core import notifications as notif
        notif.create_notification(
            username=receiver,
            title="💬 پیام جدید",
            message=f"از {sender}: {subject or '(بدون موضوع)'}",
            category="message",
        )
    except Exception:
        pass

    return mid


def list_messages(username, box="inbox"):
    security.require("messages.view")
    conn = get_connection()
    cur = conn.cursor()
    if box == "inbox":
        cur.execute("""
            SELECT * FROM messages
            WHERE receiver = ?
            ORDER BY id DESC
        """, (username,))
    else:
        cur.execute("""
            SELECT * FROM messages
            WHERE sender = ?
            ORDER BY id DESC
        """, (username,))
    rows = cur.fetchall()
    conn.close()
    return list(rows)


def mark_message_read(mid):
    security.require("messages.view")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE messages SET is_read = 1 WHERE id = ?", (mid,))
    conn.commit()
    conn.close()


def count_unread(username):
    security.require("messages.view")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*) AS c FROM messages
        WHERE receiver = ? AND is_read = 0
    """, (username,))
    row = cur.fetchone()
    conn.close()
    return row["c"] if row else 0


# ==================== تأییدها ====================
def list_pending_for_approval():
    security.require("approvals.view")
    conn = get_connection()
    cur = conn.cursor()
    items = []

    cur.execute("""
        SELECT r.id, r.title, r.report_date AS date, r.author AS who,
               p.name AS project
        FROM reports r
        LEFT JOIN projects p ON p.id = r.project_id
        WHERE r.status = 'pending'
        ORDER BY r.id DESC
    """)
    for row in cur.fetchall():
        items.append({
            "table": "reports", "id": row["id"],
            "type": "گزارش", "title": row["title"],
            "who": row["who"], "date": row["date"],
            "project": row["project"] or "-",
        })

    cur.execute("""
        SELECT e.id, e.title, e.expense_date AS date, e.created_by AS who,
               p.name AS project
        FROM expenses e
        LEFT JOIN projects p ON p.id = e.project_id
        WHERE e.status = 'pending'
        ORDER BY e.id DESC
    """)
    for row in cur.fetchall():
        items.append({
            "table": "expenses", "id": row["id"],
            "type": "هزینه", "title": row["title"],
            "who": row["who"], "date": row["date"],
            "project": row["project"] or "-",
        })

    cur.execute("""
        SELECT m.id, m.name AS title, m.material_date AS date,
               m.created_by AS who, p.name AS project
        FROM materials m
        LEFT JOIN projects p ON p.id = m.project_id
        WHERE m.status = 'pending'
        ORDER BY m.id DESC
    """)
    for row in cur.fetchall():
        items.append({
            "table": "materials", "id": row["id"],
            "type": "مصالح", "title": row["title"],
            "who": row["who"], "date": row["date"],
            "project": row["project"] or "-",
        })

    cur.execute("""
        SELECT t.id, t.work_date AS date, t.username AS who,
               p.name AS project, t.hours
        FROM timesheets t
        LEFT JOIN projects p ON p.id = t.project_id
        WHERE t.status = 'pending'
        ORDER BY t.id DESC
    """)
    for row in cur.fetchall():
        items.append({
            "table": "timesheets", "id": row["id"],
            "type": "ساعت کار",
            "title": f"{row['hours']:.1f} ساعت",
            "who": row["who"], "date": row["date"],
            "project": row["project"] or "-",
        })

    conn.close()
    return items


_APPROVAL_PERMISSIONS = {
    "reports": "reports.approve",
    "expenses": "finance.expense.edit",
    "materials": "materials.approve",
    "timesheets": "timesheets.approve",
}


def approve_item(table, item_id, approved_by):
    if table not in _APPROVAL_PERMISSIONS:
        raise ValueError("نوع نامعتبر")
    security.require_any(("approvals.manage", _APPROVAL_PERMISSIONS[table]))
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        f"UPDATE {table} SET status = 'approved', approved_by = ? WHERE id = ?",
        (approved_by, item_id))
    conn.commit()
    conn.close()
    security.audit("approve", table, item_id,
                   f"تأیید توسط {approved_by}")

    # ✅ اعلان به صاحب رکورد
    try:
        _notify_owner(table, item_id, approved_by, approved=True)
    except Exception:
        pass


def reject_item(table, item_id, approved_by):
    if table not in _APPROVAL_PERMISSIONS:
        raise ValueError("نوع نامعتبر")
    security.require_any(("approvals.manage", _APPROVAL_PERMISSIONS[table]))
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        f"UPDATE {table} SET status = 'rejected', approved_by = ? WHERE id = ?",
        (approved_by, item_id))
    conn.commit()
    conn.close()
    security.audit("reject", table, item_id,
                   f"رد توسط {approved_by}")

    # ✅ اعلان به صاحب رکورد
    try:
        _notify_owner(table, item_id, approved_by, approved=False)
    except Exception:
        pass


# ==================== کمکی ====================
def _notify_owner(table, item_id, approved_by, approved):
    """اعلان به صاحب رکورد بعد از تأیید/رد."""
    from electrocalc.core import notifications as notif

    conn = get_connection()
    cur = conn.cursor()
    info = None

    if table == "reports":
        cur.execute("SELECT title AS name, author AS who FROM reports WHERE id = ?",
                    (item_id,))
        row = cur.fetchone()
        if row:
            info = ("گزارش", row["name"], row["who"])

    elif table == "expenses":
        cur.execute("SELECT title AS name, created_by AS who FROM expenses WHERE id = ?",
                    (item_id,))
        row = cur.fetchone()
        if row:
            info = ("هزینه", row["name"], row["who"])

    elif table == "materials":
        cur.execute("SELECT name, created_by AS who FROM materials WHERE id = ?",
                    (item_id,))
        row = cur.fetchone()
        if row:
            info = ("مصالح", row["name"], row["who"])

    elif table == "timesheets":
        cur.execute("SELECT username AS who, hours FROM timesheets WHERE id = ?",
                    (item_id,))
        row = cur.fetchone()
        if row:
            info = ("ساعت کار", f"{row['hours']:.1f} ساعت", row["who"])

    conn.close()

    if not info:
        return

    kind, name, who = info
    if not who:
        return

    if approved:
        title = f"✅ {kind} شما تأیید شد"
        msg = f"{kind} «{name}» توسط {approved_by} تأیید شد"
        cat = "approval"
    else:
        title = f"❌ {kind} شما رد شد"
        msg = f"{kind} «{name}» توسط {approved_by} رد شد"
        cat = "danger"

    notif.create_notification(
        username=who,
        title=title,
        message=msg,
        category=cat,
    )