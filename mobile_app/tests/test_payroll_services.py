"""Service-level parity checks for Payroll on the Android database."""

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


def test_payroll_services_write_to_mobile_database(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(database, "get_database_path", lambda: database_path)
    database.initialize_database()

    employee = payroll.create_employee(
        {
            "personnel_code": "MOB-001",
            "full_name": "کارمند موبایل",
            "job_title": "کارشناس",
            "base_salary": 10_000_000,
        },
        user="tester",
    )
    assert employee["personnel_code"] == "MOB-001"

    rule = payroll.save_payroll_rule(
        {
            "rule_code": "MOB-BONUS",
            "title": "پاداش موبایل",
            "category": "earning",
            "rule_type": "fixed",
            "fixed_amount": 500_000,
            "target_type": "all",
        },
        user="tester",
    )
    assert rule["rule_code"] == "MOB-BONUS"
    assert payroll.list_payroll_rules()[0]["rule_code"] == "MOB-BONUS"

    attendance = payroll.save_attendance_record(
        {
            "employee_id": employee["id"],
            "work_date": "2024-05-10",
            "worked_hours": 8,
            "overtime_hours": 2,
            "night_hours": 1,
        },
        user="tester",
    )
    assert attendance["night_hours"] == 1
    assert len(payroll.list_attendance_records(employee_id=employee["id"])) == 1

    shift = payroll.save_shift(
        {
            "title": "شیفت موبایل",
            "start_time": "08:00",
            "end_time": "16:00",
            "standard_hours": 8,
        },
        user="tester",
    )
    assert shift["title"] == "شیفت موبایل"
    assert payroll.list_shifts()[0]["title"] == "شیفت موبایل"

    payroll.record_employee_salary_change(
        employee["id"],
        {
            "effective_date": "2024-01-01",
            "base_salary": 11_000_000,
            "change_reason": "تست سابقه",
        },
        user="tester",
    )
    history = payroll.get_employee_salary_history(employee["id"])
    assert len(history) == 1
    assert history[0]["base_salary"] == 11_000_000
