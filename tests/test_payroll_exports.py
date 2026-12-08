"""تست‌های خروجی‌های بانکی/بیمه/مالیات و تسویه‌حساب."""

import csv
from pathlib import Path

import pytest

from electrocalc.data.database import get_connection, init_db
from electrocalc.core import payroll as pr


TEST_CONFIG = {
    "country": "IR",
    "year": 1403,
    "title": "تنظیمات آزمون خروجی",
    "tax_exemption_monthly": 100_000_000,
    "tax_brackets": [{"min": 0, "max": 999_999_999_999, "rate": 0.0}],
    "employee_insurance_rate": 0.07,
    "employer_insurance_rate": 0.23,
    "overtime_rate": 1.4,
    "work_hours_monthly": 176,
    "housing_allowance_default": 0,
    "food_allowance_default": 0,
    "child_allowance_per_child": 0,
}


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_payroll_exports.db"
    monkeypatch.setattr("electrocalc.data.database.DB_FILE", db_file)
    monkeypatch.setattr("electrocalc.utils.paths.db_path", lambda: db_file)
    monkeypatch.setattr("electrocalc.core.payroll.exports_dir", lambda: tmp_path / "exports")
    init_db()
    yield db_file


def _paid_run(month=1, year=1403):
    pr.save_payroll_config(dict(TEST_CONFIG), user="admin")
    emp = pr.create_employee(
        {"personnel_code": "EMP-EX", "full_name": "کارمند خروجی", "base_salary": 30_000_000},
        user="admin",
    )
    run = pr.create_payroll_run("دوره", year, month, created_by="admin")
    pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 30}, user="admin")
    pr.approve_payroll_run(run["id"], approved_by="admin", user="admin")
    pr.mark_payroll_run_paid(run["id"], user="admin")
    return emp, run


def _actor_with(*permission_keys):
    from electrocalc.auth import permissions as perm_module

    username = "ex_" + "_".join(key.replace(".", "_") for key in permission_keys)[:60]
    conn = get_connection()
    try:
        conn.execute("DELETE FROM user_permissions WHERE username = ?", (username,))
        for key in permission_keys:
            conn.execute(
                "INSERT INTO user_permissions "
                "(username, permission_key, allowed, granted_by, granted_at) "
                "VALUES (?, ?, 1, 'test', '2024-01-01')",
                (username, key),
            )
        conn.commit()
    finally:
        conn.close()
    perm_module._invalidate_cache()
    return {"username": username, "role": "viewer", "is_superadmin": 0}


def test_bank_file_export():
    emp, run = _paid_run()
    result = pr.export_bank_file(1403, 1, user="admin")
    path = Path(result["path"])
    assert path.exists() and result["count"] == 1
    rows = list(csv.reader(open(path, encoding="utf-8-sig")))
    assert rows[0][0] == "personnel_code"
    assert rows[1][0] == "EMP-EX"
    assert float(rows[1][5]) > 0

    # وضعیت ناموجود → خطا
    with pytest.raises(ValueError):
        pr.export_bank_file(1403, 2, run_status="paid", user="admin")


def test_insurance_and_tax_reports():
    emp, run = _paid_run(month=3)
    ins = pr.insurance_report(1403, 3, user="admin")
    assert ins["total_insurance"] > 0
    assert ins["rows"][0]["employee_insurance"] > 0
    assert ins["rows"][0]["employer_insurance"] > 0

    tax = pr.tax_report(1403, 3, user="admin")
    assert tax["rows"]
    assert tax["total_income"] > 0

    csv_res = pr.export_tax_report_csv(1403, 3, user="admin")
    assert Path(csv_res["path"]).exists()


def test_settlement_calculation_and_save():
    emp, run = _paid_run(month=4)
    # افزودن مانده مرخصی و مزایا برای اثرگذاری روی تسویه
    pr.set_leave_balance(
        {"employee_id": emp["id"], "leave_type": "annual", "entitled_days": 26, "year": 1403},
        user="admin",
    )
    pr.save_payroll_benefit(
        {"employee_id": emp["id"], "year": 1403, "kind": "eidi", "amount": 30_000_000},
        user="admin",
    )

    calc = pr.calculate_settlement(emp["id"], settlement_date="2024-06-01", user="admin")
    assert calc["employee_id"] == emp["id"]
    keys = {b["key"] for b in calc["breakdown"]}
    assert "leave_balance" in keys and "eidi" in keys
    assert calc["total_amount"] > 0

    saved = pr.save_settlement(
        {
            "employee_id": emp["id"],
            "settlement_date": "2024-06-01",
            "total_amount": calc["total_amount"],
            "breakdown": calc["breakdown"],
            "status": "paid",
        },
        user="admin",
    )
    assert saved["status"] == "paid"
    assert saved["breakdown"]

    rows = pr.list_settlements(employee_id=emp["id"], user="admin")
    assert len(rows) == 1
    assert rows[0]["status_label"] == "پرداخت‌شده"

    with pytest.raises(ValueError):
        pr.calculate_settlement(99999, user="admin")


def test_exports_permissions():
    emp, run = _paid_run(month=5)
    nobody = _actor_with()
    with pytest.raises(PermissionError):
        pr.export_bank_file(1403, 5, user=nobody)
    with pytest.raises(PermissionError):
        pr.insurance_report(1403, 5, user=nobody)
    with pytest.raises(PermissionError):
        pr.calculate_settlement(emp["id"], user=nobody)

    viewer = _actor_with("payroll.view")
    assert pr.insurance_report(1403, 5, user=viewer)["rows"]
    assert pr.tax_report(1403, 5, user=viewer)["rows"]
    calc = pr.calculate_settlement(emp["id"], user=viewer)
    assert calc["total_amount"] >= 0
    with pytest.raises(PermissionError):
        pr.export_bank_file(1403, 5, user=viewer)
    with pytest.raises(PermissionError):
        pr.save_settlement(
            {"employee_id": emp["id"], "total_amount": 1}, user=viewer
        )

    exporter = _actor_with("payroll.export")
    res = pr.export_bank_file(1403, 5, user=exporter)
    assert Path(res["path"]).exists()

    manager = _actor_with("payroll.employees.manage")
    saved = pr.save_settlement(
        {"employee_id": emp["id"], "total_amount": 1000, "status": "draft"},
        user=manager,
    )
    assert saved["status"] == "draft"
