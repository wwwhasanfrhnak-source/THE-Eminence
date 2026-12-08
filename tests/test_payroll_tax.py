"""تست‌های معافیت‌های مالیاتی و اسناد مالیاتی."""

import pytest

from electrocalc.data.database import get_connection, init_db
from electrocalc.core import payroll as pr


TEST_CONFIG = {
    "country": "IR",
    "year": 1403,
    "title": "تنظیمات آزمون مالیات",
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


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_payroll_tax.db"
    monkeypatch.setattr("electrocalc.data.database.DB_FILE", db_file)
    monkeypatch.setattr("electrocalc.utils.paths.db_path", lambda: db_file)
    monkeypatch.setattr("electrocalc.core.payroll.exports_dir", lambda: tmp_path)
    init_db()
    yield db_file


def _employee(**overrides):
    data = {
        "personnel_code": "EMP-TX",
        "full_name": "کارمند مالیات",
        "base_salary": 150_000_000,
    }
    data.update(overrides)
    return pr.create_employee(data, user="admin")


def _actor_with(*permission_keys):
    from electrocalc.auth import permissions as perm_module

    username = "tx_" + "_".join(key.replace(".", "_") for key in permission_keys)[:60]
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


def test_tax_exemption_crud_and_total():
    emp = _employee(personnel_code="EMP-T1")
    ex = pr.save_tax_exemption(
        {
            "employee_id": emp["id"], "exemption_type": "family",
            "title": "معافیت خانوادگی", "amount": 10_000_000,
            "period_start": "2024-01-01", "period_end": "2024-12-29",
        },
        user="admin",
    )
    assert ex["exemption_type_label"] == "معافیت خانوادگی"
    total = pr.employee_tax_exemption_total(emp["id"], as_of="2024-06-01", user="admin")
    assert total == pytest.approx(10_000_000)
    # خارج از بازه → صفر
    assert pr.employee_tax_exemption_total(emp["id"], as_of="2025-06-01", user="admin") == 0

    # غیرفعال → صفر
    pr.save_tax_exemption({"id": ex["id"], "employee_id": emp["id"], "status": "inactive"}, user="admin")
    assert pr.employee_tax_exemption_total(emp["id"], as_of="2024-06-01", user="admin") == 0

    with pytest.raises(ValueError):
        pr.save_tax_exemption({"employee_id": emp["id"], "exemption_type": "bad"}, user="admin")


def test_tax_exemption_reduces_slip_tax():
    pr.save_payroll_config(dict(TEST_CONFIG), user="admin")
    emp = _employee(personnel_code="EMP-T2", base_salary=150_000_000)

    # بدون معافیت
    run1 = pr.create_payroll_run("فروردین", 1403, 1, created_by="admin")
    slip1 = pr.save_slip_in_run(run1["id"], emp["id"], {"worked_days": 30}, user="admin")
    tax_before = slip1["tax_amount"]

    # با معافیت فعال ۵۰ میلیون → مالیات باید کمتر شود
    pr.save_tax_exemption(
        {
            "employee_id": emp["id"], "exemption_type": "other",
            "amount": 50_000_000,
            "period_start": "2024-01-01", "period_end": "2099-12-31",
        },
        user="admin",
    )
    run2 = pr.create_payroll_run("اردیبهشت", 1403, 2, created_by="admin")
    slip2 = pr.save_slip_in_run(run2["id"], emp["id"], {"worked_days": 30}, user="admin")
    assert slip2["tax_amount"] < tax_before


def test_tax_document_from_slips():
    pr.save_payroll_config(dict(TEST_CONFIG), user="admin")
    emp = _employee(personnel_code="EMP-T3", base_salary=150_000_000)
    run = pr.create_payroll_run("فروردین", 1403, 1, created_by="admin")
    pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 30}, user="admin")
    pr.approve_payroll_run(run["id"], approved_by="admin", user="admin")

    doc = pr.build_tax_document_from_slips(emp["id"], 1403, user="admin")
    assert doc["kind"] == "withholding"
    assert doc["total_income"] > 0
    assert doc["status"] == "draft"

    docs = pr.list_tax_documents(employee_id=emp["id"], year=1403, user="admin")
    assert len(docs) == 1

    # upsert همان سال/نوع → بدون رکورد تکراری
    doc2 = pr.build_tax_document_from_slips(emp["id"], 1403, user="admin")
    assert doc2["id"] == doc["id"]

    with pytest.raises(ValueError):
        pr.build_tax_document_from_slips(99999, 1403, user="admin")


def test_tax_permissions():
    emp = _employee(personnel_code="EMP-T4")
    pr.save_tax_exemption(
        {"employee_id": emp["id"], "exemption_type": "other", "amount": 1000},
        user="admin",
    )
    nobody = _actor_with()
    with pytest.raises(PermissionError):
        pr.list_tax_exemptions(user=nobody)
    with pytest.raises(PermissionError):
        pr.save_tax_exemption(
            {"employee_id": emp["id"], "exemption_type": "other", "amount": 1},
            user=nobody,
        )

    viewer = _actor_with("payroll.view")
    assert len(pr.list_tax_exemptions(user=viewer)) == 1
    assert pr.employee_tax_exemption_total(emp["id"], user=viewer) == 1000
    with pytest.raises(PermissionError):
        pr.save_tax_exemption(
            {"employee_id": emp["id"], "exemption_type": "other", "amount": 1},
            user=viewer,
        )

    manager = _actor_with("payroll.rules.manage")
    saved = pr.save_tax_exemption(
        {"employee_id": emp["id"], "exemption_type": "disability", "amount": 2000},
        user=manager,
    )
    assert saved["exemption_type_label"] == "معافیت جانبازان"
