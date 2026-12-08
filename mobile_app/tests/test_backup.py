import importlib.util
import sqlite3
import zipfile
from pathlib import Path

import pytest


BACKUP_MODULE = Path(__file__).resolve().parents[1] / "core" / "backup.py"
SPEC = importlib.util.spec_from_file_location(
    "mobile_backup_under_test", BACKUP_MODULE
)
mobile_backup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mobile_backup)


def _create_database(path, value):
    with sqlite3.connect(str(path)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("CREATE TABLE sample (value TEXT NOT NULL)")
        connection.execute("INSERT INTO sample (value) VALUES (?)", (value,))


def test_backup_includes_committed_wal_data(tmp_path):
    db_path = tmp_path / "source.db"
    backup_dir = tmp_path / "backups"
    connection = sqlite3.connect(str(db_path))
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("CREATE TABLE sample (value TEXT NOT NULL)")
    connection.execute("INSERT INTO sample (value) VALUES ('wal value')")
    connection.commit()

    backup_path = Path(
        mobile_backup.create_backup(db_path, backup_dir, "WAL test")
    )
    connection.close()

    with zipfile.ZipFile(backup_path) as archive:
        with archive.open("electrocalc.db") as snapshot:
            snapshot_path = tmp_path / "snapshot.db"
            snapshot_path.write_bytes(snapshot.read())
    with sqlite3.connect(str(snapshot_path)) as snapshot_db:
        value = snapshot_db.execute("SELECT value FROM sample").fetchone()[0]

    assert value == "wal value"


def test_restore_validates_database_and_keeps_a_safety_backup(tmp_path):
    backup_dir = tmp_path / "backups"
    source_db = tmp_path / "source.db"
    current_db = tmp_path / "current.db"
    _create_database(source_db, "restored value")
    _create_database(current_db, "current value")
    backup_path = mobile_backup.create_backup(source_db, backup_dir)

    assert mobile_backup.restore_backup(backup_path, current_db, backup_dir)

    with sqlite3.connect(str(current_db)) as connection:
        value = connection.execute("SELECT value FROM sample").fetchone()[0]

    backups = list(backup_dir.glob("backup_*.zip"))
    assert value == "restored value"
    assert len(backups) == 2


def test_invalid_restore_does_not_replace_current_database(tmp_path):
    backup_dir = tmp_path / "backups"
    current_db = tmp_path / "current.db"
    _create_database(current_db, "keep current")
    invalid_backup = tmp_path / "invalid.zip"
    with zipfile.ZipFile(invalid_backup, "w") as archive:
        archive.writestr("electrocalc.db", "not a sqlite database")

    with pytest.raises(sqlite3.DatabaseError):
        mobile_backup.restore_backup(invalid_backup, current_db, backup_dir)

    with sqlite3.connect(str(current_db)) as connection:
        value = connection.execute("SELECT value FROM sample").fetchone()[0]
    assert value == "keep current"
    assert not list(backup_dir.glob("backup_*.zip"))
