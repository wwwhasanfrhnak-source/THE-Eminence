"""Service-level checks for exports and settlements on the Android DB."""

import csv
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


def test_exports_and_settlement_on_mobile(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    export_dir = tmp_path / "exports"
    monkeypatch.setattr(database, "get_database_path", lambda: database_path)
    database.initialize_database()

    payroll.save_payroll_config(
        {
            "country": "IR", "year": 1403, "title": "t",
            "tax_exemption_monthly": 1, "tax_brackets": [],
            "employee_insurance_rate": 0.07, "employer_insurance_rate": 0.23,
            "overtime_rate": 1.4, "work_hours_monthly": 176,
            "housing_allowance_default": 0, "food_allowance_default": 0,
            "child_allowance_per_child": 0,
        }
    )
    emp = payroll.create_employee(
        {"personnel_code": "MOB-EX", "full_name": "خروجی موبایل", "base_salary": 25_000_000},
        user="tester",
    )
    run = payroll.create_payroll_run("فروردین", 1403, 1, created_by="tester")
    payroll.save_slip_in_run(run["id"], emp["id"], {"worked_days": 30}, user="tester")
    payroll.approve_payroll_run(run["id"], approved_by="tester", user="tester")
    payroll.mark_payroll_run_paid(run["id"], user="tester")

    bank = payroll.export_bank_file(1403, 1, user="tester")
    assert Path(bank["path"]).exists() and bank["count"] == 1

    ins = payroll.insurance_report(1403, 1, user="tester")
    assert ins["total_insurance"] > 0
    tax = payroll.tax_report(1403, 1, user="tester")
    assert tax["rows"]

    calc = payroll.calculate_settlement(emp["id"], settlement_date="2024-06-01", user="tester")
    assert "total_amount" in calc
    saved = payroll.save_settlement(
        {"employee_id": emp["id"], "settlement_date": "2024-06-01",
         "total_amount": calc["total_amount"], "breakdown": calc["breakdown"]},
        user="tester",
    )
    assert saved["employee_id"] == emp["id"]
    assert payroll.list_settlements(employee_id=emp["id"], user="tester")

    import sqlite3

    with sqlite3.connect(database_path) as conn:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
    assert {"employee_settlements", "tax_exemptions", "tax_documents"} <= tables
    assert payroll._MOBILE_DB == database_path.resolve()
