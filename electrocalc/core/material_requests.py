"""درخواست مصالح — مهندس می‌سازه، مدیر تأیید می‌کنه، برای مشتری می‌ره."""

from datetime import datetime
from electrocalc.auth import security
from electrocalc.data.database import get_connection


STATUS_FA = {
    "pending": "در انتظار بررسی",
    "approved": "تأیید شده",
    "sent": "ارسال شده به مشتری",
    "rejected": "رد شده",
}


def create_request(project_id, requester, title, description="",
                    items_text="", total_estimate=0, customer_name=""):
    security.require("requests.create")
    if not title.strip():
        raise ValueError("عنوان درخواست الزامی است.")
    if not project_id:
        raise ValueError("پروژه الزامی است.")

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO material_requests
            (project_id, requester, title, description, items_text,
             total_estimate, status, customer_name, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)
        """, (project_id, requester, title.strip(), description,
              items_text, total_estimate, customer_name,
              datetime.now().isoformat()))
        conn.commit()
        rid = cur.lastrowid
    finally:
        conn.close()
    security.audit("create", "material_request", rid,
                   f"ثبت درخواست {title.strip()}")

    # اعلان به مدیرها
    try:
        from electrocalc.core import notifications as notif
        notif.notify_admins(
            title="📋 درخواست مصالح جدید",
            message=f"{requester} برای پروژه درخواست «{title}» ثبت کرد",
            category="info",
            permission="requests.approve",
        )
    except Exception:
        pass

    return rid


def list_requests(requester=None, status=None, project_id=None):
    security.require("requests.view")
    conn = get_connection()
    cur = conn.cursor()
    query = """
        SELECT r.*, p.name AS project_name
        FROM material_requests r
        LEFT JOIN projects p ON p.id = r.project_id
        WHERE 1=1
    """
    params = []
    if requester:
        query += " AND r.requester = ?"
        params.append(requester)
    if status:
        query += " AND r.status = ?"
        params.append(status)
    if project_id:
        query += " AND r.project_id = ?"
        params.append(project_id)
    query += " ORDER BY r.id DESC"
    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()
    return list(rows)


def get_request(rid):
    security.require_any(("requests.view", "requests.approve",
                          "requests.edit"))
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT r.*, p.name AS project_name
        FROM material_requests r
        LEFT JOIN projects p ON p.id = r.project_id
        WHERE r.id = ?
    """, (rid,))
    row = cur.fetchone()
    conn.close()
    return row


def update_status(rid, new_status, admin_note="", approved_by=""):
    """تغییر وضعیت درخواست (فقط admin)."""
    security.require("requests.approve")
    if new_status not in STATUS_FA:
        raise ValueError("وضعیت نامعتبر")
    conn = get_connection()
    cur = conn.cursor()
    try:
        now = datetime.now().isoformat()
        cur.execute("""
            UPDATE material_requests
            SET status = ?, admin_note = ?, approved_by = ?, approved_at = ?
            WHERE id = ?
        """, (new_status, admin_note, approved_by, now, rid))
        conn.commit()

        # اطلاع به مهندس
        try:
            req = get_request(rid)
            if req:
                from electrocalc.core import notifications as notif
                title_map = {
                    "approved": "✅ درخواست شما تأیید شد",
                    "sent": "📤 درخواست شما به مشتری ارسال شد",
                    "rejected": "❌ درخواست شما رد شد",
                }
                notif.create_notification(
                    username=req["requester"],
                    title=title_map.get(new_status, "وضعیت درخواست تغییر کرد"),
                    message=f"درخواست «{req['title']}»",
                    category="approval" if new_status == "approved"
                             else "danger" if new_status == "rejected"
                             else "info",
                )
        except Exception:
            pass

        security.audit(
            "approve" if new_status in ("approved", "sent") else "reject",
            "material_request", rid,
            f"تغییر وضعیت درخواست به {STATUS_FA.get(new_status, new_status)}",
        )
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_request(rid):
    security.require("requests.delete")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM material_requests WHERE id = ?", (rid,))
    conn.commit()
    conn.close()
    security.audit("delete", "material_request", rid,
                   f"حذف درخواست {rid}")


def count_pending():
    """تعداد درخواست‌های در انتظار تأیید."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*) AS c FROM material_requests
        WHERE status = 'pending'
    """)
    row = cur.fetchone()
    conn.close()
    return row["c"] if row else 0


def get_customers_list():
    """لیست مشتریان برای dropdown."""
    security.require_any((
        "requests.create", "requests.view", "requests.edit",
        "projects.view", "customers.view",
    ))
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT customer FROM projects WHERE customer IS NOT NULL AND customer != '' ORDER BY customer")
    rows = cur.fetchall()
    conn.close()
    return [r["customer"] for r in rows]