"""مسیرهای مشترک برنامه — سازگار با اجرای سورس و نسخه‌ی frozen."""

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _source_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _bundle_root() -> Path:
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return _source_root()


def app_dir() -> Path:
    """پوشه‌ی برنامه: کنار EXE یا ریشه‌ی سورس."""
    if is_frozen():
        return Path(sys.executable).parent
    return _source_root()


def _is_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test"
        probe.write_bytes(b"")
        probe.unlink()
        return True
    except OSError:
        return False


_DATA_DIR = None


def data_dir() -> Path:
    """پوشه‌ی داده‌های کاربر (دیتابیس، خروجی‌ها، پشتیبان‌ها)."""
    global _DATA_DIR
    if _DATA_DIR is not None:
        return _DATA_DIR

    override = os.environ.get("ELECTROCALC_DATA_DIR")
    if override:
        _DATA_DIR = Path(override).expanduser().resolve()
        return _DATA_DIR

    base = app_dir()
    if is_frozen() and not _is_writable(base):
        local = os.environ.get("LOCALAPPDATA") or str(
            Path.home() / "AppData" / "Local")
        base = Path(local) / "THE Eminence"
    _DATA_DIR = base
    return _DATA_DIR


def assets_dir() -> Path:
    """پوشه‌ی دارایی‌های همراه برنامه (فقط خواندنی)."""
    bundle_assets = _bundle_root() / "assets"
    if bundle_assets.exists():
        return bundle_assets
    return data_dir() / "assets"


def get_asset_path(filename: str) -> str:
    """مسیر کامل فایل داخل assets — مستقل از پوشه‌ی اجرا و نسخه‌ی frozen."""
    return str(assets_dir() / str(filename).replace("\\", "/"))


def ensure_dir(path) -> Path:
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return data_dir() / "electrocalc.db"


def exports_dir() -> Path:
    return ensure_dir(data_dir() / "exports")


def uploads_dir() -> Path:
    return ensure_dir(data_dir() / "uploads")


def backups_dir() -> Path:
    return ensure_dir(data_dir() / "backups")


def logs_dir() -> Path:
    return ensure_dir(data_dir() / "logs")


def media_dir() -> Path:
    return ensure_dir(data_dir() / "media")
