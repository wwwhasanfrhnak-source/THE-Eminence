"""Service-level checks for Loans/Advances on the Android database."""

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
    "title": "loan-test",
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


def test_loans_write_to_mobile_database_and_settle_via_payroll(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(database, "get_database_path", lambda: database_path)
    database.initialize_database()

    payroll.save_payroll_config(dict(CONFIG))
    employee = payroll.create_employee(
        {
            "personnel_code": "MOB-LOAN",
            "full_name": "کارمند وام موبایل",
            "base_salary": 20_000_000,
        },
        user="tester",
    )

    loan = payroll.create_loan(
        {
            "employee_id": employee["id"],
            "loan_type": "loan",
            "title": "وام موبایل",
            "principal": 2_000_000,
            "installment_count": 2,
            "first_due_date": "2024-04-01",
        },
        user="tester",
    )
    assert loan["status"] == "active"
    assert len(loan["installments"]) == 2
    assert loan["outstanding"] == 2_000_000
    assert payroll._MOBILE_DB == database_path.resolve()

    # فروردین ۱۴۰۳ → قسط اول خودکار کسر می‌شود.
    run = payroll.create_payroll_run("فروردین", 1403, 1, created_by="tester")
    slip = payroll.save_slip_in_run(run["id"], employee["id"], {"worked_days": 30}, user="tester")
    assert slip["loan_deduction"] == 1_000_000

    payroll.approve_payroll_run(run["id"], approved_by="tester", user="tester")
    payroll.mark_payroll_run_paid(run["id"], user="tester")

    settled = payroll.get_loan(loan["id"], user="tester")
    assert settled["installments"][0]["status"] == "paid"
    assert settled["installments"][0]["payroll_run_id"] == run["id"]
    assert settled["outstanding"] == 1_000_000

    balance = payroll.get_employee_loan_balance(employee["id"], user="tester")
    assert balance["outstanding"] == 1_000_000
    assert balance["open_installments"] == 1

    # تسویه دستی قسط دوم از طریق UI موبایل.
    second = settled["installments"][1]
    payroll.record_loan_payment(second["id"], payment_ref="MOB-1", user="tester")
    done = payroll.get_loan(loan["id"], user="tester")
    assert done["status"] == "completed"
    assert payroll.loan_summary()["outstanding"] == 0

    # جدول اقساط واقعاً در همان دیتابیس موبایل ساخته شده است.
    import sqlite3

    with sqlite3.connect(database_path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    assert {"payroll_loans", "payroll_loan_installments"} <= tables
