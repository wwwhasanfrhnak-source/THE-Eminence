"""Service-level checks for Workshops/Contracts on the Android database."""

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

CONFIG = {
    "country": "IR",
    "year": 1403,
    "title": "ws-test",
    "tax_exemption_monthly": 100_000_000,
    "tax_brackets": [
        {"min": 0, "max": 100_000_000, "rate": 0.0},
        {"min": 100_000_000, "max": 999_999_999_999, "rate": 0.10},
    ],
    "employee_insurance_rate": 0.07,
    "employer_insurance_rate": 0.23,
    "overtime_rate": 1.4,
    "work_hours_monthly": 176,
    "housing_allowance_default": 0,
    "food_allowance_default": 0,
    "child_allowance_per_child": 0,
}


def test_workshops_write_to_mobile_database(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(database, "get_database_path", lambda: database_path)
    database.initialize_database()

    payroll.save_payroll_config(dict(CONFIG))
    employee = payroll.create_employee(
        {"personnel_code": "MOB-WS", "full_name": "کارمند موبایل", "base_salary": 30_000_000},
        user="tester",
    )

    ws = payroll.save_workshop({"code": "M1", "title": "کارگاه موبایل"}, user="tester")
    item = payroll.save_contract_item(
        {"workshop_id": ws["id"], "title": "پیمان موبایل", "quantity": 10, "unit_price": 1000},
        user="tester",
    )
    assert item["workshop_title"] == "کارگاه موبایل"

    assignment = payroll.assign_work(
        {"employee_id": employee["id"], "workshop_id": ws["id"],
         "contract_item_id": item["id"], "start_date": "2024-04-01",
         "allocation_percent": 50},
        user="tester",
    )
    assert assignment["is_open"] is True

    run = payroll.create_payroll_run("فروردین", 1403, 1, created_by="tester")
    payroll.save_slip_in_run(run["id"], employee["id"], {"worked_days": 30}, user="tester")
    payroll.approve_payroll_run(run["id"], approved_by="tester", user="tester")

    report = payroll.workshop_payroll_report(
        workshop_id=ws["id"], year=1403, month=1, user="tester"
    )
    assert report["rows"]
    assert report["total_gross"] == report["rows"][0]["allocated_gross"]

    payroll.end_work_assignment(assignment["id"], end_date="2024-05-01", user="tester")
    active = payroll.list_work_assignments(
        employee_id=employee["id"], active_on="2024-06-01", user="tester"
    )
    assert active == []

    import sqlite3

    with sqlite3.connect(database_path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    assert {"workshops", "contract_items", "employee_work_assignments"} <= tables
    assert payroll._MOBILE_DB == database_path.resolve()
