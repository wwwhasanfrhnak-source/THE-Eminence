"""WAL-safe ZIP backup, restore with automatic pre-restore safety snapshot."""

import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


def _now_stamp():
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")


def create_backup(db_path: Path, backup_dir: Path, description: str = "") -> str:
    db_path = Path(db_path)
    if not db_path.is_file():
        raise FileNotFoundError("پایگاه داده برای پشتیبان‌گیری وجود ندارد.")

    backup_dir.mkdir(parents=True, exist_ok=True)
    out_zip = backup_dir / f"backup_{_now_stamp()}.zip"

    fd, snapshot_path = tempfile.mkstemp(prefix=".snapshot_", suffix=".db", dir=str(backup_dir))
    os.close(fd)
    snapshot = Path(snapshot_path)
    archive_fd, archive_path = tempfile.mkstemp(
        prefix=".backup_", suffix=".zip", dir=str(backup_dir)
    )
    os.close(archive_fd)
    archive = Path(archive_path)

    try:
        with closing(sqlite3.connect(str(db_path), timeout=10)) as source:
            with closing(sqlite3.connect(str(snapshot), timeout=10)) as target:
                source.backup(target)
                integrity = target.execute("PRAGMA integrity_check").fetchone()
                if not integrity or integrity[0] != "ok":
                    raise sqlite3.DatabaseError(
                        "اعتبار پایگاه داده در نسخه پشتیبان تأیید نشد."
                    )

        metadata = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "description": description,
            "version": "1.0.0",
        }
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(snapshot, "electrocalc.db")
            zf.writestr("metadata.json", json.dumps(metadata, ensure_ascii=False, indent=2))
        archive.replace(out_zip)
        return str(out_zip)
    finally:
        if snapshot.exists():
            snapshot.unlink()
        if archive.exists():
            archive.unlink()


def list_backups(backup_dir: Path) -> list[dict]:
    if not backup_dir.exists():
        return []
    result = []
    for f in sorted(backup_dir.glob("backup_*.zip"), reverse=True):
        try:
            size = f.stat().st_size
            meta = {}
            with zipfile.ZipFile(f, "r") as zf:
                if "metadata.json" in zf.namelist():
                    meta = json.loads(zf.read("metadata.json").decode("utf-8"))
            result.append({
                "path": str(f),
                "name": f.name,
                "size": size,
                "size_str": f"{size / (1024*1024):.2f} MB" if size >= 1024*1024 else f"{size / 1024:.1f} KB",
                "created_at": meta.get("created_at", ""),
                "description": meta.get("description", ""),
            })
        except Exception:
            pass
    return result


def restore_backup(zip_path: Path, db_path: Path, backup_dir: Path) -> bool:
    zip_path = Path(zip_path)
    db_path = Path(db_path)
    backup_dir = Path(backup_dir)
    if not zip_path.exists():
        raise FileNotFoundError("فایل پشتیبان وجود ندارد.")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    fd, candidate_path = tempfile.mkstemp(
        prefix=".restore_", suffix=".db", dir=str(db_path.parent)
    )
    os.close(fd)
    candidate = Path(candidate_path)

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
            if names.count("electrocalc.db") != 1:
                raise ValueError("فایل پشتیبان باید دقیقاً یک دیتابیس داشته باشد.")
            with zf.open("electrocalc.db") as source, open(candidate, "wb") as target:
                shutil.copyfileobj(source, target)

        with closing(sqlite3.connect(str(candidate), timeout=10)) as check:
            integrity = check.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise sqlite3.DatabaseError(
                    "دیتابیس داخل فایل پشتیبان سالم نیست."
                )

        if db_path.is_file():
            create_backup(
                db_path,
                backup_dir,
                description="پشتیبان خودکار قبل از بازیابی",
            )
            with closing(sqlite3.connect(str(candidate), timeout=10)) as source:
                with closing(sqlite3.connect(str(db_path), timeout=10)) as target:
                    source.backup(target)
        else:
            os.replace(str(candidate), str(db_path))
        return True
    finally:
        if candidate.exists():
            candidate.unlink()
