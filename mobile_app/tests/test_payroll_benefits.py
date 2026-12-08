"""Service-level checks for Eidi/Seniority/Child allowance on Android DB."""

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


def test_benefits_on_mobile_database(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(database, "get_database_path", lambda: database_path)
    database.initialize_database()

    payroll.save_payroll_config(
        {
            "country": "IR", "year": 1403, "title": "t",
            "tax_exemption_monthly": 1, "tax_brackets": [],
            "employee_insurance_rate": 0.07, "employer_insurance_rate": 0.23,
            "overtime_rate": 1.4, "work_hours_monthly": 176,
            "housing_allowance_default": 0, "food_allowance_default": 0,
            "child_allowance_per_child": 2_000_000,
        }
    )
    emp = payroll.create_employee(
        {"personnel_code": "MOB-BN", "full_name": "مزایا موبایل", "base_salary": 24_000_000},
        user="tester",
    )
    payroll.save_employee_dependent(
        {"employee_id": emp["id"], "full_name": "فرزند", "relation": "child", "is_insured": True},
        user="tester",
    )

    eidi = payroll.run_benefit_calculation("eidi", emp["id"], 1403, months_worked=12, user="tester")
    assert eidi["kind"] == "eidi" and eidi["amount"] > 0
    sen = payroll.run_benefit_calculation("seniority", emp["id"], 1403, user="tester")
    assert sen["kind"] == "seniority"
    child = payroll.run_benefit_calculation("child_allowance", emp["id"], 1403, user="tester")
    assert child["amount"] == 2_000_000

    summary = payroll.benefits_summary(employee_id=emp["id"], year=1403, user="tester")
    assert summary["grand_total"] > 0

    import sqlite3

    with sqlite3.connect(database_path) as conn:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
    assert "payroll_benefits" in tables
    assert payroll._MOBILE_DB == database_path.resolve()
