"""تست‌های محاسبه عیدی، سنوات و حق اولاد."""

import pytest

from electrocalc.data.database import get_connection, init_db
from electrocalc.core import payroll as pr


TEST_CONFIG = {
    "country": "IR",
    "year": 1403,
    "title": "تنظیمات آزمون مزایا",
    "tax_exemption_monthly": 100_000_000,
    "tax_brackets": [{"min": 0, "max": 999_999_999_999, "rate": 0.0}],
    "employee_insurance_rate": 0.07,
    "employer_insurance_rate": 0.23,
    "overtime_rate": 1.4,
    "work_hours_monthly": 176,
    "housing_allowance_default": 0,
    "food_allowance_default": 0,
    "child_allowance_per_child": 5_000_000,
}


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_payroll_benefits.db"
    monkeypatch.setattr("electrocalc.data.database.DB_FILE", db_file)
    monkeypatch.setattr("electrocalc.utils.paths.db_path", lambda: db_file)
    init_db()
    yield db_file


def _employee(**overrides):
    data = {
        "personnel_code": "EMP-BN",
        "full_name": "کارمند مزایا",
        "base_salary": 30_000_000,
    }
    data.update(overrides)
    return pr.create_employee(data, user="admin")


def _actor_with(*permission_keys):
    from electrocalc.auth import permissions as perm_module

    username = "bn_" + "_".join(key.replace(".", "_") for key in permission_keys)[:60]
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


def test_eidi_calculation_bounds():
    pr.save_payroll_config(dict(TEST_CONFIG), user="admin")
    emp = _employee(personnel_code="EMP-E1", base_salary=30_000_000)

    # کارکرد کامل ۱۲ ماه → حداقل یک ماه، حداکثر ۳ ماه
    full = pr.calculate_eidi(emp["id"], 1403, months_worked=12, user="admin")
    assert full["amount"] == pytest.approx(30_000_000)

    half = pr.calculate_eidi(emp["id"], 1403, months_worked=6, user="admin")
    assert half["amount"] == pytest.approx(15_000_000)

    # سقف ۳ ماه
    long = pr.calculate_eidi(emp["id"], 1403, months_worked=12, user="admin")
    assert long["amount"] <= 30_000_000 * 3

    with pytest.raises(ValueError):
        pr.calculate_eidi(99999, 1403, months_worked=6, user="admin")


def test_seniority_and_child_allowance():
    pr.save_payroll_config(dict(TEST_CONFIG), user="admin")
    emp = _employee(personnel_code="EMP-S1", base_salary=30_000_000)

    sen = pr.calculate_seniority(emp["id"], year=1403, years=5, user="admin")
    assert sen["amount"] == pytest.approx((30_000_000 / 30) * 5)

    # دو فرزند بیمه‌شده → ۲ × ۵ میلیون
    pr.save_employee_dependent(
        {"employee_id": emp["id"], "full_name": "فرزند ۱", "relation": "child", "is_insured": True},
        user="admin",
    )
    pr.save_employee_dependent(
        {"employee_id": emp["id"], "full_name": "فرزند ۲", "relation": "child", "is_insured": True},
        user="admin",
    )
    pr.save_employee_dependent(
        {"employee_id": emp["id"], "full_name": "همسر", "relation": "spouse", "is_insured": True},
        user="admin",
    )
    child = pr.calculate_child_allowance(emp["id"], month=1403, user="admin")
    assert child["children_count"] == 2
    assert child["amount"] == pytest.approx(10_000_000)


def test_save_and_summary_upsert():
    pr.save_payroll_config(dict(TEST_CONFIG), user="admin")
    emp = _employee(personnel_code="EMP-U1")

    first = pr.run_benefit_calculation("eidi", emp["id"], 1403, months_worked=12, user="admin")
    assert first["kind"] == "eidi"
    assert first["amount"] > 0

    # upsert: دوباره محاسبه با کارکرد کمتر → مبلغ کمتر، بدون رکورد تکراری
    second = pr.run_benefit_calculation("eidi", emp["id"], 1403, months_worked=6, user="admin")
    assert second["id"] == first["id"]
    assert second["amount"] == pytest.approx(first["amount"] / 2)
    assert len(pr.list_payroll_benefits(employee_id=emp["id"], user="admin")) == 1

    pr.run_benefit_calculation("seniority", emp["id"], 1403, user="admin")
    summary = pr.benefits_summary(employee_id=emp["id"], year=1403, user="admin")
    assert summary["grand_total"] == pytest.approx(
        summary["totals"]["eidi"] + summary["totals"]["seniority"]
    )

    with pytest.raises(ValueError):
        pr.save_payroll_benefit({"employee_id": emp["id"], "year": 1403, "kind": "bad", "amount": 1}, user="admin")
    with pytest.raises(ValueError):
        pr.save_payroll_benefit({"employee_id": emp["id"], "kind": "eidi", "amount": 1}, user="admin")


def test_benefits_permissions():
    emp = _employee(personnel_code="EMP-BP")
    pr.save_payroll_benefit(
        {"employee_id": emp["id"], "year": 1403, "kind": "eidi", "amount": 1000},
        user="admin",
    )
    nobody = _actor_with()
    with pytest.raises(PermissionError):
        pr.list_payroll_benefits(user=nobody)
    with pytest.raises(PermissionError):
        pr.calculate_eidi(emp["id"], 1403, months_worked=6, user=nobody)

    viewer = _actor_with("payroll.view")
    assert len(pr.list_payroll_benefits(user=viewer)) == 1
    calc = pr.calculate_eidi(emp["id"], 1403, months_worked=12, user=viewer)
    assert calc["amount"] >= 0
    with pytest.raises(PermissionError):
        pr.save_payroll_benefit(
            {"employee_id": emp["id"], "year": 1403, "kind": "eidi", "amount": 5},
            user=viewer,
        )

    manager = _actor_with("payroll.employees.manage")
    saved = pr.save_payroll_benefit(
        {"employee_id": emp["id"], "year": 1403, "kind": "eidi", "amount": 5000},
        user=manager,
    )
    assert saved["amount"] == pytest.approx(5000)
