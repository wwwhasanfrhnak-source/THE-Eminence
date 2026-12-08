"""Service-level checks for Leave/Absence/Mission on the Android database."""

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
    "title": "leave-test",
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


def test_leave_writes_to_mobile_database_and_feeds_payroll(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(database, "get_database_path", lambda: database_path)
    database.initialize_database()

    payroll.save_payroll_config(dict(CONFIG))
    employee = payroll.create_employee(
        {
            "personnel_code": "MOB-LEAVE",
            "full_name": "کارمند مرخصی موبایل",
            "base_salary": 30_000_000,
        },
        user="tester",
    )

    payroll.set_leave_balance(
        {"employee_id": employee["id"], "leave_type": "annual",
         "year": 1403, "entitled_days": 10},
        user="tester",
    )
    req = payroll.create_leave_request(
        {"employee_id": employee["id"], "leave_type": "annual",
         "title": "مرخصی تست", "start_date": "2024-04-01",
         "end_date": "2024-04-05"},
        user="tester",
    )
    assert req["status"] == "pending"
    approved = payroll.approve_leave_request(req["id"], user="tester")
    assert approved["status"] == "approved"

    # حضور روزانه باید ۸ ساعت مرخصی paid در هر روز داشته باشد.
    records = payroll.list_attendance_records(
        employee_id=employee["id"], start_date="2024-04-01",
        end_date="2024-04-05", user="tester",
    )
    assert len(records) == 5
    assert all(r["leave_hours"] == 8 for r in records)
    assert all(r["leave_type"] == "paid" for r in records)

    # مانده: ۱۰ استحقاقی منهای ۵ استفاده.
    summary = payroll.leave_balance_summary(
        employee_id=employee["id"], year=1403, user="tester"
    )
    annual = next(b for b in summary if b["leave_type"] == "annual")
    assert annual["used_days"] == 5
    assert annual["remaining_days"] == 5

    # اتصال به حقوق: مرخصی با حقوق جزو کارکرد روزانه است
    # (۱ تا ۵ آوریل داخل فروردین ۱۴۰۳ است).
    run = payroll.create_payroll_run("فروردین", 1403, 1, created_by="tester")
    slip = payroll.save_slip_in_run(run["id"], employee["id"], {}, user="tester")
    assert slip["worked_days"] == 5

    # لغو → برگشت مانده و حذف اثر حضور.
    payroll.cancel_leave_request(req["id"], user="tester")
    records_after = payroll.list_attendance_records(
        employee_id=employee["id"], start_date="2024-04-01",
        end_date="2024-04-05", user="tester",
    )
    assert all(r["leave_hours"] == 0 for r in records_after)
    summary_after = payroll.leave_balance_summary(
        employee_id=employee["id"], year=1403, user="tester"
    )
    annual_after = next(b for b in summary_after if b["leave_type"] == "annual")
    assert annual_after["used_days"] == 0

    # جداول در همان دیتابیس موبایل ساخته شده‌اند.
    import sqlite3

    with sqlite3.connect(database_path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        cols = {
            row[1]
            for row in conn.execute(
                "PRAGMA table_info(attendance_records)"
            ).fetchall()
        }
    assert {"leave_requests", "leave_balances"} <= tables
    assert "leave_request_id" in cols
    assert payroll._MOBILE_DB == database_path.resolve()
