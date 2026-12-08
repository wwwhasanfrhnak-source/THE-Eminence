"""جستجوی سراسری در همه اطلاعات."""

from electrocalc.auth import security
from electrocalc.data.database import get_connection


def _scope():
    actor = security.current_actor()
    name = security.actor_username()
    return actor, name


def _allowed(permission):
    return security.has(permission)


def search_all(query, limit=10):
    """
    جستجو در همه جدول‌ها.
    خروجی: دیکشنری {دسته: لیست نتایج}
    """
    if not query or len(query.strip()) < 2:
        return {}

    q = f"%{query.strip()}%"
    results = {}
    _actor, me = _scope()

    conn = get_connection()
    cur = conn.cursor()

    # ---- پروژه‌ها ----
    if _allowed("projects.view"):
        try:
            base = """
                SELECT DISTINCT p.id, p.name, p.customer FROM projects p
                LEFT JOIN project_members m ON m.project_id = p.id
                WHERE (p.name LIKE ? OR p.customer LIKE ? OR p.description LIKE ?)
            """
            params = [q, q, q]
            if me and not _allowed("projects.edit"):
                base += " AND (p.created_by = ? OR m.username = ?)"
                params += [me, me]
            base += " ORDER BY p.id DESC LIMIT ?"
            params.append(limit)
            cur.execute(base, params)
            rows = [{"id": r["id"], "title": r["name"],
                     "subtitle": r["customer"] or ""} for r in cur.fetchall()]
            if rows:
                results["📁 پروژه‌ها"] = rows
        except Exception:
            pass

    # ---- کاربران ----
    if _allowed("users.view"):
        try:
            cur.execute("""
                SELECT id, username, full_name, role FROM users
                WHERE username LIKE ? OR full_name LIKE ? OR phone LIKE ?
                LIMIT ?
            """, (q, q, q, limit))
            rows = []
            for r in cur.fetchall():
                role_fa = {"admin": "مدیر", "engineer": "مهندس",
                           "viewer": "ناظر"}.get(r["role"], r["role"])
                rows.append({"id": r["id"],
                             "title": r["full_name"] or r["username"],
                             "subtitle": f"@{r['username']}  —  {role_fa}"})
            if rows:
                results["👥 کاربران"] = rows
        except Exception:
            pass

    # ---- گزارش‌ها ----
    if _allowed("reports.view"):
        try:
            base = """
                SELECT r.id, r.title, r.author, p.name AS project_name
                FROM reports r
                LEFT JOIN projects p ON p.id = r.project_id
                WHERE (r.title LIKE ? OR r.description LIKE ?)
            """
            params = [q, q]
            if me and not _allowed("reports.approve"):
                base += " AND r.author = ?"
                params.append(me)
            base += " ORDER BY r.id DESC LIMIT ?"
            params.append(limit)
            cur.execute(base, params)
            rows = [{"id": r["id"], "title": r["title"],
                     "subtitle": f"{r['author']}  —  {r['project_name'] or 'بدون پروژه'}"}
                    for r in cur.fetchall()]
            if rows:
                results["📝 گزارش‌ها"] = rows
        except Exception:
            pass

    # ---- هزینه‌ها ----
    if _allowed("finance.view"):
        try:
            base = """
                SELECT e.id, e.title, e.amount, p.name AS project_name
                FROM expenses e
                LEFT JOIN projects p ON p.id = e.project_id
                WHERE (e.title LIKE ? OR e.description LIKE ?)
            """
            params = [q, q]
            if me and not _allowed("finance.reports_view"):
                base += " AND e.created_by = ?"
                params.append(me)
            base += " ORDER BY e.id DESC LIMIT ?"
            params.append(limit)
            cur.execute(base, params)
            rows = [{"id": r["id"], "title": r["title"],
                     "subtitle": f"{r['amount']:,.0f} تومان  —  {r['project_name'] or '-'}"}
                    for r in cur.fetchall()]
            if rows:
                results["💰 هزینه‌ها"] = rows
        except Exception:
            pass

    # ---- مصالح ----
    if _allowed("materials.view"):
        try:
            base = """
                SELECT m.id, m.name, m.total_price, p.name AS project_name
                FROM materials m
                LEFT JOIN projects p ON p.id = m.project_id
                WHERE (m.name LIKE ? OR m.description LIKE ?)
            """
            params = [q, q]
            if me and not _allowed("materials.approve"):
                base += " AND m.created_by = ?"
                params.append(me)
            base += " ORDER BY m.id DESC LIMIT ?"
            params.append(limit)
            cur.execute(base, params)
            rows = [{"id": r["id"], "title": r["name"],
                     "subtitle": f"{r['total_price']:,.0f} تومان  —  {r['project_name'] or '-'}"}
                    for r in cur.fetchall()]
            if rows:
                results["🔧 مصالح"] = rows
        except Exception:
            pass

    # ---- پیام‌ها ----
    if _allowed("messages.view"):
        try:
            if me:
                cur.execute("""
                    SELECT id, subject, sender, body FROM messages
                    WHERE (sender = ? OR receiver = ?)
                      AND (subject LIKE ? OR body LIKE ?)
                    ORDER BY id DESC LIMIT ?
                """, (me, me, q, q, limit))
            else:
                cur.execute("""
                    SELECT id, subject, sender, body FROM messages
                    WHERE (subject LIKE ? OR body LIKE ?)
                    ORDER BY id DESC LIMIT ?
                """, (q, q, limit))
            rows = [{"id": r["id"], "title": r["subject"] or "(بدون موضوع)",
                     "subtitle": f"از {r['sender']}: {r['body'][:50] if r['body'] else ''}"}
                    for r in cur.fetchall()]
            if rows:
                results["💬 پیام‌ها"] = rows
        except Exception:
            pass

    # ---- فایل‌ها ----
    if _allowed("files.view"):
        try:
            base = """
                SELECT id, title, uploaded_by FROM files
                WHERE (title LIKE ? OR description LIKE ?)
            """
            params = [q, q]
            if me and not _allowed("files.edit"):
                base += " AND uploaded_by = ?"
                params.append(me)
            base += " ORDER BY id DESC LIMIT ?"
            params.append(limit)
            cur.execute(base, params)
            rows = [{"id": r["id"], "title": r["title"],
                     "subtitle": f"آپلود: {r['uploaded_by'] or '-'}"}
                    for r in cur.fetchall()]
            if rows:
                results["📎 فایل‌ها"] = rows
        except Exception:
            pass

    # ---- ساعات کار ----
    if _allowed("timesheets.view"):
        try:
            base = """
                SELECT t.id, t.username, t.work_date, t.hours, p.name AS project_name
                FROM timesheets t
                LEFT JOIN projects p ON p.id = t.project_id
                WHERE (t.username LIKE ? OR t.description LIKE ?)
            """
            params = [q, q]
            if me and not _allowed("timesheets.approve"):
                base += " AND t.username = ?"
                params.append(me)
            base += " ORDER BY t.id DESC LIMIT ?"
            params.append(limit)
            cur.execute(base, params)
            rows = [{"id": r["id"], "title": f"{r['username']} - {r['hours']:.1f} ساعت",
                     "subtitle": f"{r['work_date'] or ''}  —  {r['project_name'] or '-'}"}
                    for r in cur.fetchall()]
            if rows:
                results["⏰ ساعات کار"] = rows
        except Exception:
            pass

    conn.close()
    return results