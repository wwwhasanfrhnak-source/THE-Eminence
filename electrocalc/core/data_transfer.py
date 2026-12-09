"""خروجی/ورودی رمزنگاری‌شده کل اطلاعات برای انتقال از راه دور."""

import os
import tempfile
from pathlib import Path

from electrocalc.auth import security
from electrocalc.core import backup as backup_module
from electrocalc.core.account_transfer import decrypt_bytes, encrypt_bytes
from electrocalc.utils.logger import log
from electrocalc.utils.paths import data_dir

PENDING_RESTORE_NAME = backup_module.PENDING_RESTORE_NAME


def export_data(path: str, passphrase: str,
                description: str = "خروجی انتقال اطلاعات") -> dict:
    """ساخت فایل رمزشده حاوی کل دیتابیس + فایل‌ها."""
    security.require("backup.create")
    fd, tmp_name = tempfile.mkstemp(prefix=".ecdata_", suffix=".zip",
                                    dir=str(backup_module.BACKUPS_DIR))
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        backup_module.build_backup_zip(tmp, description)
        blob = tmp.read_bytes()
    finally:
        tmp.unlink(missing_ok=True)

    token = encrypt_bytes(blob, passphrase)
    Path(path).write_bytes(token)
    log.info(f"فایل اطلاعات خروجی ساخته شد: {path}")
    security.audit("backup", "data_export", Path(path).name,
                   "خروجی انتقال اطلاعات")
    return {"path": path}


def import_data(path: str, passphrase: str) -> str:
    """رمزگشایی فایل اطلاعات و آماده‌سازی برای اعمال در شروع بعدی."""
    security.require("backup.restore")
    src = Path(path)
    if not src.exists():
        raise ValueError("فایل اطلاعات پیدا نشد.")
    blob = src.read_bytes()
    try:
        zbytes = decrypt_bytes(blob, passphrase)
    except ValueError:
        raise
    if not zbytes.startswith(b"PK"):
        raise ValueError("فایل اطلاعات نامعتبر است.")

    dest = data_dir() / PENDING_RESTORE_NAME
    dest.write_bytes(zbytes)
    log.info(f"فایل اطلاعات برای اعمال در شروع بعدی آماده شد: {dest}")
    security.audit("restore", "data_import", src.name,
                   "ورود فایل اطلاعات برای اعمال در شروع بعدی")
    return str(dest)
