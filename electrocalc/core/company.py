"""اطلاعات شرکت."""

import shutil
from datetime import datetime
from pathlib import Path

from electrocalc.auth import security
from electrocalc.data.database import get_connection
from electrocalc.utils.paths import media_dir

MEDIA_DIR = media_dir()


def get_company():
    """اطلاعات شرکت رو برمی‌گردونه. اگه نبود، یه رکورد خالی می‌سازه."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM company WHERE id = 1")
    row = cur.fetchone()
    if not row:
        cur.execute("""
            INSERT INTO company (id, name, updated_at)
            VALUES (1, 'شرکت من', ?)
        """, (datetime.now().isoformat(),))
        conn.commit()
        cur.execute("SELECT * FROM company WHERE id = 1")
        row = cur.fetchone()
    conn.close()
    return row


def save_company(name="", address="", phone="", email="",
                 website="", registration="", tax_id="",
                 economic_code=""):
    """ذخیره اطلاعات شرکت."""
    security.require("company.edit")
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            UPDATE company
            SET name = ?, address = ?, phone = ?, email = ?,
                website = ?, registration = ?, tax_id = ?,
                economic_code = ?, updated_at = ?
            WHERE id = 1
        """, (name, address, phone, email, website, registration,
              tax_id, economic_code, datetime.now().isoformat()))
        conn.commit()
        security.audit("update", "company", 1,
                       "ویرایش اطلاعات شرکت")
        return cur.rowcount > 0
    finally:
        conn.close()


def set_logo(source_path):
    """کپی لوگو به پوشه‌ی رسانه و ذخیره مسیرش."""
    security.require("company.edit")
    src = Path(source_path)
    if not src.exists():
        raise ValueError("فایل لوگو پیدا نشد.")
    ext = src.suffix.lower()
    dest = MEDIA_DIR / f"company_logo{ext}"
    shutil.copy(source_path, dest)

    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE company SET logo_path = ?, updated_at = ? WHERE id = 1",
                (str(dest), datetime.now().isoformat()))
    conn.commit()
    conn.close()
    return str(dest)


def remove_logo():
    """حذف لوگو."""
    security.require("company.edit")
    c = get_company()
    if c and c["logo_path"]:
        try:
            Path(c["logo_path"]).unlink(missing_ok=True)
        except Exception:
            pass
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE company SET logo_path = '' WHERE id = 1")
    conn.commit()
    conn.close()