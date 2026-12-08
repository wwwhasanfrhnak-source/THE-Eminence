import importlib.util
import sys
from contextlib import closing
from pathlib import Path

import pytest


DATABASE_MODULE = Path(__file__).resolve().parents[1] / "database.py"
MOBILE_APP_DIR = str(DATABASE_MODULE.parent)
if MOBILE_APP_DIR not in sys.path:
    sys.path.insert(0, MOBILE_APP_DIR)
SPEC = importlib.util.spec_from_file_location(
    "mobile_work_database_under_test", DATABASE_MODULE
)
mobile_database = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mobile_database)


def test_report_approval_only_changes_pending_reports(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(
        mobile_database, "get_database_path", lambda: database_path
    )
    mobile_database.initialize_database()

    project_id = mobile_database.create_project("Approval test")
    report_id = mobile_database.create_report(
        project_id, "worker", "Daily report"
    )

    mobile_database.update_report_status(report_id, "approved", "reviewer")
    with pytest.raises(ValueError, match="در انتظار"):
        mobile_database.update_report_status(report_id, "approved", "reviewer")

    with closing(mobile_database.get_connection()) as connection:
        report = connection.execute(
            "SELECT status, approved_by FROM reports WHERE id = ?",
            (report_id,),
        ).fetchone()
    assert report["status"] == "approved"
    assert report["approved_by"] == "reviewer"
