"""Service-level checks for the Personnel File on the Android database."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MOBILE_APP = ROOT / "mobile_app"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(MOBILE_APP) not in sys.path:
    sys.path.insert(0, str(MOBILE_APP))

import database  # noqa: E402
import core.payroll as payroll  # noqa: E402


def test_personnel_file_on_mobile_database(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(database, "get_database_path", lambda: database_path)
    database.initialize_database()

    emp = payroll.create_employee(
        {"personnel_code": "MOB-PF", "full_name": "پرونده موبایل", "base_salary": 20_000_000},
        user="tester",
    )
    contract = payroll.save_employee_contract(
        {
            "employee_id": emp["id"], "contract_no": "C-9",
            "contract_type": "permanent", "start_date": "2024-04-01",
            "job_title": "تکنسین",
        },
        user="tester",
    )
    assert contract["contract_type_label"] == "دائم"

    decree = payroll.save_employee_decree(
        {
            "employee_id": emp["id"], "decree_type": "transfer",
            "title": "انتقال به واحد ", "record_history": True,
        },
        user="tester",
    )
    history = payroll.list_employee_history(employee_id=emp["id"], user="tester")
    assert len(history) == 1 and history[0]["decree_id"] == decree["id"]

    dep = payroll.save_employee_dependent(
        {"employee_id": emp["id"], "full_name": "همسر", "relation": "spouse"},
        user="tester",
    )
    assert dep["relation_label"] == "همسر"
    payroll.delete_employee_dependent(dep["id"], user="tester")
    assert payroll.list_employee_dependents(employee_id=emp["id"], user="tester") == []

    summary = payroll.personnel_file_summary(emp["id"], user="tester")
    assert summary["employee"]["id"] == emp["id"]
    assert len(summary["contracts"]) == 1
    assert len(summary["decrees"]) == 1
    assert len(summary["history"]) == 1

    import sqlite3

    with sqlite3.connect(database_path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    assert {
        "employee_contracts", "employee_decrees",
        "employee_dependents", "employee_history",
    } <= tables
    assert payroll._MOBILE_DB == database_path.resolve()
