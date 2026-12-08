"""بررسی سلامت و فشرده‌سازی دیتابیس."""

import sqlite3
from pathlib import Path


def check_integrity(db_path: Path) -> dict:
    if not db_path.exists():
        return {"ok": False, "message": "فایل دیتابیس موجود نیست.", "size": 0}
    size = db_path.stat().st_size
    try:
        with sqlite3.connect(str(db_path)) as conn:
            row = conn.execute("PRAGMA integrity_check").fetchone()
            status = row[0] if row else "unknown"
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            return {
                "ok": status == "ok",
                "message": "✅ دیتابیس سالم است" if status == "ok" else f"❌ مشکل: {status}",
                "size": size,
                "size_str": f"{size / (1024*1024):.2f} MB" if size >= 1024*1024 else f"{size / 1024:.1f} KB",
                "tables_count": len(tables),
            }
    except Exception as exc:
        return {"ok": False, "message": f"خطا در اتصال: {exc}", "size": size}


def vacuum_database(db_path: Path) -> bool:
    try:
        with sqlite3.connect(str(db_path)) as conn:
            conn.execute("VACUUM")
        return True
    except Exception:
        return False
