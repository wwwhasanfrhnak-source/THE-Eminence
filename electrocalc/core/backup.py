"""پشتیبان‌گیری و بازیابی — سازگار با WAL و نسخه‌ی frozen."""

import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from electrocalc.auth import security
from electrocalc.data.database import DB_FILE, get_connection
from electrocalc.utils.logger import log
from electrocalc.utils.paths import backups_dir, data_dir, media_dir, uploads_dir

PROJECT_DIR = data_dir()
UPLOADS_DIR = uploads_dir()
MEDIA_DIR = media_dir()
BACKUPS_DIR = backups_dir()

_SQLITE_HEADER = b"SQLite format 3\x00"


def _timestamp():
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def _snapshot_db(dest: Path) -> None:
    """کپی سازگار از دیتابیس در حالت WAL با SQLite Backup API."""
    source = get_connection()
    try:
        target = sqlite3.connect(str(dest))
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()


def _write_tree(zf: zipfile.ZipFile, folder: Path, root: Path) -> None:
    if not folder.exists():
        return
    for file_path in folder.rglob("*"):
        if file_path.is_file():
            zf.write(file_path, str(file_path.relative_to(root)))


PENDING_RESTORE_NAME = "pending_restore.zip"


def build_backup_zip(dest, description=""):
    """ساخت فایل ZIP پشتیبان در مسیر دلخواه (بدون بررسی مجوز)."""
    dest = Path(dest)
    fd, snapshot_name = tempfile.mkstemp(prefix=".snapshot_", suffix=".db",
                                         dir=str(BACKUPS_DIR))
    os.close(fd)
    snapshot = Path(snapshot_name)

    try:
        _snapshot_db(snapshot)
        metadata = {
            "created_at": datetime.now().isoformat(),
            "description": description,
            "has_db": snapshot.exists(),
            "has_uploads": UPLOADS_DIR.exists(),
            "has_media": MEDIA_DIR.exists(),
        }

        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(snapshot, "electrocalc.db")
            _write_tree(zf, UPLOADS_DIR, PROJECT_DIR)
            _write_tree(zf, MEDIA_DIR, PROJECT_DIR)
            zf.writestr("metadata.json",
                        json.dumps(metadata, ensure_ascii=False, indent=2))
    finally:
        snapshot.unlink(missing_ok=True)
    return str(dest)


def create_backup(description=""):
    """ساخت پشتیبان ZIP از دیتابیس، فایل‌های آپلودی و رسانه."""
    security.require("backup.create")
    dest = BACKUPS_DIR / f"backup_{_timestamp()}.zip"
    build_backup_zip(dest, description)

    log.info(f"پشتیبان ساخته شد: {dest}")
    security.audit("backup", "backup", dest.name,
                   f"ساخت پشتیبان {dest.name}")
    return str(dest)


def list_backups():
    """لیست همه پشتیبان‌ها."""
    security.require("backup.view")
    result = []
    for f in sorted(BACKUPS_DIR.glob("backup_*.zip"), reverse=True):
        try:
            size = f.stat().st_size
            with zipfile.ZipFile(f, "r") as zf:
                if "metadata.json" in zf.namelist():
                    meta = json.loads(zf.read("metadata.json").decode("utf-8"))
                else:
                    meta = {}
            result.append({
                "path": str(f),
                "name": f.name,
                "size": size,
                "size_str": _format_size(size),
                "created_at": meta.get("created_at", ""),
                "description": meta.get("description", ""),
            })
        except Exception as e:
            log.error(f"خطا در خواندن {f}: {e}")
    return result


def _format_size(size):
    if size < 1024:
        return f"{size} B"
    elif size < 1024 * 1024:
        return f"{size/1024:.1f} KB"
    elif size < 1024 * 1024 * 1024:
        return f"{size/(1024*1024):.1f} MB"
    return f"{size/(1024*1024*1024):.2f} GB"


def _is_safe_member(name: str) -> bool:
    if name.startswith(("/", "\\")) or ".." in Path(name).parts:
        return False
    return name.startswith(("uploads/", "media/", "assets/"))


def _extract_backup(src):
    """استخراج دیتابیس و فایل‌ها از ZIP پشتیبان (بدون بررسی مجوز)."""
    data_root = PROJECT_DIR.resolve()

    with zipfile.ZipFile(src, "r") as zf:
        names = set(zf.namelist())

        if "electrocalc.db" in names:
            fd, temp_name = tempfile.mkstemp(prefix=".restore_", suffix=".db",
                                             dir=str(data_root))
            os.close(fd)
            temp_path = Path(temp_name)
            try:
                with zf.open("electrocalc.db") as source, open(temp_path, "wb") as target:
                    shutil.copyfileobj(source, target)

                with open(temp_path, "rb") as handle:
                    if handle.read(16) != _SQLITE_HEADER:
                        raise ValueError("فایل دیتابیس داخل پشتیبان معتبر نیست.")

                check = sqlite3.connect(str(temp_path))
                try:
                    result = check.execute("PRAGMA quick_check").fetchone()
                    if not result or result[0] != "ok":
                        raise ValueError("دیتابیس پشتیبان سالم نیست.")
                finally:
                    check.close()

                try:
                    os.replace(temp_path, DB_FILE)
                except PermissionError as exc:
                    raise RuntimeError(
                        "دیتابیس در حال استفاده است؛ برنامه را ببندید و دوباره تلاش کنید."
                    ) from exc

                for suffix in ("-wal", "-shm"):
                    Path(str(DB_FILE) + suffix).unlink(missing_ok=True)
            finally:
                temp_path.unlink(missing_ok=True)

        for name in names:
            if name.endswith("/") or not _is_safe_member(name):
                continue
            target = (data_root / name).resolve()
            if data_root not in target.parents:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(name) as source, open(target, "wb") as output:
                shutil.copyfileobj(source, output)


def restore_backup(backup_path, auto_backup=True):
    """بازیابی از فایل پشتیبان با محافظت در برابر path traversal."""
    security.require("backup.restore")
    src = Path(backup_path)
    if not src.exists():
        raise ValueError("فایل پشتیبان پیدا نشد.")

    if auto_backup:
        create_backup(description="auto-backup قبل از بازیابی")

    _extract_backup(src)

    log.info(f"بازیابی انجام شد از: {src}")
    security.audit("restore", "backup", src.name,
                   f"بازیابی از پشتیبان {src.name}")
    return True


def apply_pending_restore():
    """اعمال بازیابیِ در صف هنگام شروع برنامه (قبل از init_db)."""
    src = data_dir() / PENDING_RESTORE_NAME
    if not src.exists():
        return False
    try:
        _extract_backup(src)
    finally:
        src.unlink(missing_ok=True)
    log.info(f"بازیابی معوق انجام شد از: {src.name}")
    return True


def delete_backup(backup_path):
    """حذف فایل پشتیبان (فقط داخل پوشه‌ی backups)."""
    security.require("backup.delete")
    p = Path(backup_path).resolve()
    if p.parent != BACKUPS_DIR.resolve():
        raise ValueError("مسیر پشتیبان معتبر نیست.")
    if p.exists():
        p.unlink()
        security.audit("delete", "backup", p.name,
                       f"حذف پشتیبان {p.name}")
        return True
    return False


def get_backup_size_total():
    security.require("backup.view")
    """مجموع حجم همه پشتیبان‌ها."""
    return sum(f.stat().st_size for f in BACKUPS_DIR.glob("backup_*.zip"))
