"""تست‌های تکمیلی موتور حقوق: فرمول‌ها، سوابق، حضور/شیفت و مجوزها."""

import pytest

from electrocalc.data.database import get_connection, init_db
from electrocalc.core import payroll as pr


TEST_CONFIG = {
    "country": "IR",
    "year": 1403,
    "title": "تنظیمات آزمون توسعه‌یافته",
    "tax_exemption_monthly": 100_000_000,
    "tax_brackets": [
        {"min": 0, "max": 100_000_000, "rate": 0.0},
        {"min": 100_000_000, "max": 200_000_000, "rate": 0.10},
        {"min": 200_000_000, "max": 999_999_999_999, "rate": 0.15},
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
    db_file = tmp_path / "test_payroll_extended.db"
    monkeypatch.setattr("electrocalc.data.database.DB_FILE", db_file)
    monkeypatch.setattr("electrocalc.utils.paths.db_path", lambda: db_file)
    monkeypatch.setattr("electrocalc.core.payroll.exports_dir", lambda: tmp_path)
    init_db()
    yield db_file


def _configure():
    return pr.save_payroll_config(dict(TEST_CONFIG), user="system")


def _employee(**overrides):
    data = {
        "personnel_code": "EMP-X1",
        "full_name": "کارمند آزمون",
        "department": "فنی",
        "employment_type": "full_time",
        "base_salary": 20_000_000,
    }
    data.update(overrides)
    return pr.create_employee(data, user="admin")


def _actor_with(*permission_keys):
    from electrocalc.auth import permissions as perm_module

    username = "ext_" + "_".join(key.replace(".", "_") for key in permission_keys)[:60]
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


def test_configurable_rule_types_targeting_and_windows():
    _configure()
    emp = _employee(personnel_code="EMP-RULES", base_salary=20_000_000)

    pr.save_payroll_rule(
        {"rule_code": "FIXED-1", "title": "ثابت", "category": "earning", "rule_type": "fixed", "fixed_amount": 1_000_000},
        user="admin",
    )
    pr.save_payroll_rule(
        {
            "rule_code": "PCT-10",
            "title": "درصد بخش",
            "category": "bonus",
            "rule_type": "percentage",
            "percentage_rate": 0.10,
            "base_variable": "base_salary",
            "target_type": "department",
            "target_value": "فنی",
        },
        user="admin",
    )
    pr.save_payroll_rule(
        {
            "rule_code": "FORM-5",
            "title": "فرمول ساده",
            "category": "earning",
            "rule_type": "formula",
            "formula_expression": "base_salary * 0.05",
            "target_type": "employment_type",
            "target_value": "full_time",
        },
        user="admin",
    )
    pr.save_payroll_rule(
        {
            "rule_code": "BRK-DED",
            "title": "کسورات پله‌ای",
            "category": "deduction",
            "rule_type": "bracket",
            "base_variable": "base_salary",
            "brackets": [
                {"min": 0, "max": 10_000_000, "rate": 0.10},
                {"min": 10_000_000, "max": 30_000_000, "rate": 0.20},
            ],
            "exemption_amount": 0,
        },
        user="admin",
    )
    # این سه قاعده نباید اعمال شوند: بخش نامرتبط، بازه آینده و غیرفعال.
    pr.save_payroll_rule(
        {"rule_code": "WRONG-DEPT", "title": "بخش دیگر", "category": "earning", "rule_type": "fixed", "fixed_amount": 777_000_000, "target_type": "department", "target_value": "اداری"},
        user="admin",
    )
    pr.save_payroll_rule(
        {"rule_code": "FUTURE", "title": "آینده", "category": "earning", "rule_type": "fixed", "fixed_amount": 888_000_000, "start_date": "2025-01-01"},
        user="admin",
    )
    pr.save_payroll_rule(
        {"rule_code": "DISABLED", "title": "غیرفعال", "category": "earning", "rule_type": "fixed", "fixed_amount": 999_000_000, "is_enabled": False},
        user="admin",
    )

    run = pr.create_payroll_run("قواعد کامل", 1403, 1, created_by="admin")
    slip = pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 30, "overtime_hours": 0}, user="admin")

    assert slip["gross_salary"] == pytest.approx(24_000_000.0, abs=0.01)
    assert slip["rule_allowances"] == pytest.approx(4_000_000.0, abs=0.01)
    assert slip["rule_deductions"] == pytest.approx(3_000_000.0, abs=0.01)
    assert slip["employee_insurance"] == pytest.approx(1_400_000.0, abs=0.01)
    assert slip["employer_insurance"] == pytest.approx(4_600_000.0, abs=0.01)
    assert slip["tax_amount"] == 0.0
    assert slip["total_deductions"] == pytest.approx(4_400_000.0, abs=0.01)
    assert slip["net_salary"] == pytest.approx(19_600_000.0, abs=0.01)
    codes = {item.get("rule_code") for item in slip["rule_details"]}
    assert {"FIXED-1", "PCT-10", "FORM-5", "BRK-DED"}.issubset(codes)
    assert "WRONG-DEPT" not in codes and "FUTURE" not in codes and "DISABLED" not in codes


def test_salary_history_drives_slip_base_for_period():
    _configure()
    emp = _employee(personnel_code="EMP-SAL-HIST", base_salary=10_000_000)
    pr.record_employee_salary_change(
        emp["id"], {"effective_date": "2024-01-01", "base_salary": 12_000_000, "change_reason": "تغییر اول"}, user="admin"
    )
    pr.record_employee_salary_change(
        emp["id"], {"effective_date": "2025-06-01", "base_salary": 15_000_000, "change_reason": "تغییر دوم"}, user="admin"
    )

    run = pr.create_payroll_run("فروردین ۱۴۰۳", 1403, 1, created_by="admin")
    slip = pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 30, "overtime_hours": 0}, user="admin")
    assert slip["base_salary"] == pytest.approx(12_000_000.0, abs=0.01)
    assert slip["salary_effective_date"] == "2024-01-01"

    later_run = pr.create_payroll_run("تیر ۱۴۰۴", 1404, 4, created_by="admin")
    later_slip = pr.save_slip_in_run(later_run["id"], emp["id"], {"worked_days": 30, "overtime_hours": 0}, user="admin")
    assert later_slip["base_salary"] == pytest.approx(15_000_000.0, abs=0.01)
    assert later_slip["salary_effective_date"] == "2025-06-01"


def test_attendance_shifts_and_special_hours_feed_slip():
    _configure()
    emp = _employee(personnel_code="EMP-ATT-X", base_salary=20_000_000)
    shift = pr.save_shift(
        {"title": "شیفت آزمایشی", "start_time": "08:00", "end_time": "16:00", "standard_hours": 8, "is_night_shift": 1},
        user="admin",
    )
    assert shift["is_night_shift"] == 1

    # فروردین ۱۴۰۳ شمسی = ۲۰۲۴-۰۳-۲۰ تا ۲۰۲۴-۰۴-۱۹ میلادی.
    pr.save_attendance_record(
        {"employee_id": emp["id"], "work_date": "2024-04-01", "worked_hours": 160, "overtime_hours": 12, "night_hours": 5, "holiday_hours": 2, "mission_hours": 1},
        user="admin",
    )
    pr.save_attendance_record(
        {"employee_id": emp["id"], "work_date": "2024-04-02", "worked_hours": 80, "overtime_hours": 4, "night_hours": 1},
        user="admin",
    )
    pr.save_attendance_record(
        {"employee_id": emp["id"], "work_date": "2024-05-01", "worked_hours": 999, "overtime_hours": 999, "night_hours": 999},
        user="admin",
    )

    run = pr.create_payroll_run("حضور فروردین", 1403, 1, created_by="admin")
    slip = pr.save_slip_in_run(run["id"], emp["id"], {}, user="admin")

    assert slip["worked_days"] == 30.0
    assert slip["overtime_hours"] == 16.0
    assert slip["night_hours"] == 6.0
    assert slip["holiday_hours"] == 2.0
    assert slip["mission_hours"] == 1.0
    assert slip["overtime_amount"] == pytest.approx(2_545_454.55, abs=0.01)
    assert slip["night_amount"] == pytest.approx(681_818.18, abs=0.01)
    assert slip["holiday_amount"] == pytest.approx(227_272.73, abs=0.01)
    assert slip["mission_amount"] == pytest.approx(113_636.36, abs=0.01)
    assert slip["gross_salary"] == pytest.approx(23_568_181.82, abs=0.01)

    override = pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 15, "overtime_hours": 2}, user="admin")
    assert override["worked_days"] == 15.0
    assert override["overtime_hours"] == 2.0
    assert override["night_hours"] == 6.0


def test_new_payroll_permissions_and_safe_formulas():
    _configure()
    emp = _employee(personnel_code="EMP-PERM-X", base_salary=10_000_000)
    rule = pr.save_payroll_rule(
        {"rule_code": "PERM-RULE", "title": "قاعده مجوز", "category": "earning", "rule_type": "fixed", "fixed_amount": 100_000},
        user="admin",
    )
    attendance = pr.save_attendance_record(
        {"employee_id": emp["id"], "work_date": "2024-04-03", "worked_hours": 8}, user="admin"
    )
    shift = pr.save_shift({"title": "شیفت مجوز", "start_time": "08:00", "end_time": "16:00"}, user="admin")
    pr.record_employee_salary_change(emp["id"], {"effective_date": "2024-01-01", "base_salary": 11_000_000}, user="admin")

    forbidden = _actor_with()
    forbidden_calls = [
        lambda: pr.list_payroll_rules(user=forbidden),
        lambda: pr.list_attendance_records(user=forbidden),
        lambda: pr.list_shifts(user=forbidden),
        lambda: pr.get_employee_salary_history(emp["id"], user=forbidden),
        lambda: pr.save_payroll_rule({"rule_code": "NO", "title": "بدون مجوز", "category": "earning"}, user=forbidden),
        lambda: pr.save_attendance_record({"employee_id": emp["id"], "work_date": "2024-04-04"}, user=forbidden),
        lambda: pr.save_shift({"title": "بدون مجوز", "start_time": "08:00", "end_time": "16:00"}, user=forbidden),
        lambda: pr.record_employee_salary_change(emp["id"], {"effective_date": "2024-01-02", "base_salary": 1}, user=forbidden),
    ]
    for call in forbidden_calls:
        with pytest.raises(PermissionError):
            call()

    viewer = _actor_with("payroll.view")
    assert pr.list_payroll_rules(user=viewer)
    assert pr.list_attendance_records(user=viewer)
    assert pr.list_shifts(user=viewer)
    assert pr.get_employee_salary_history(emp["id"], user=viewer)
    with pytest.raises(PermissionError):
        pr.save_payroll_rule({"rule_code": "VIEWER", "title": "بدون مجوز", "category": "earning"}, user=viewer)
    with pytest.raises(PermissionError):
        pr.save_attendance_record({"employee_id": emp["id"], "work_date": "2024-04-05"}, user=viewer)

    rules_manager = _actor_with("payroll.view", "payroll.rules.manage")
    assert pr.save_payroll_rule({"rule_code": "RULE-OK", "title": "مجاز", "category": "earning", "rule_type": "fixed", "fixed_amount": 1}, user=rules_manager)["rule_code"] == "RULE-OK"
    assert pr.delete_payroll_rule(rule["id"], user=rules_manager) is True
    with pytest.raises(PermissionError):
        pr.save_attendance_record({"employee_id": emp["id"], "work_date": "2024-04-06"}, user=rules_manager)

    attendance_manager = _actor_with("payroll.view", "payroll.attendance.manage")
    assert pr.save_attendance_record({"employee_id": emp["id"], "work_date": "2024-04-07", "worked_hours": 7}, user=attendance_manager)["worked_hours"] == 7
    assert pr.save_shift({"title": "شیفت مجاز", "start_time": "09:00", "end_time": "17:00"}, user=attendance_manager)["title"] == "شیفت مجاز"
    assert pr.delete_shift(shift["id"], user=attendance_manager) is True
    with pytest.raises(PermissionError):
        pr.save_payroll_rule({"rule_code": "ATT-NO", "title": "بدون مجوز", "category": "earning"}, user=attendance_manager)
    assert pr.delete_attendance_record(attendance["id"], user=attendance_manager) is True


def test_formula_safety_and_custom_slip_items():
    _configure()
    emp = _employee(personnel_code="EMP-CUSTOM", base_salary=20_000_000)

    with pytest.raises(ValueError):
        pr.save_payroll_rule({"rule_code": "EVIL", "title": "خطرناک", "category": "earning", "rule_type": "formula", "formula_expression": "__import__('os').system('echo bad')"}, user="admin")
    with pytest.raises(ValueError):
        pr._safe_formula("base_salary / 0", {"base_salary": 10})
    with pytest.raises(ValueError):
        pr._safe_formula("unknown_variable + 1", {"base_salary": 10})
    assert pr._safe_formula("base_salary * 0.1 + 1000", {"base_salary": 10_000_000}) == 1_001_000.0

    run = pr.create_payroll_run("آیتم دستی", 1403, 2, created_by="admin")
    slip = pr.save_slip_in_run(
        run["id"],
        emp["id"],
        {
            "worked_days": 30,
            "overtime_hours": 0,
            "custom_items": [
                {"title": "پاداش دستی", "type": "earning", "amount": 500_000},
                {"title": "کسر دستی", "type": "deduction", "amount": 200_000},
            ],
        },
        user="admin",
    )
    assert slip["gross_salary"] == pytest.approx(20_500_000.0, abs=0.01)
    assert slip["total_deductions"] == pytest.approx(1_600_000.0, abs=0.01)
    assert slip["net_salary"] == pytest.approx(18_900_000.0, abs=0.01)
    detail = pr.get_slip(slip["id"])
    assert any(item.get("title") == "پاداش دستی" for item in detail.get("custom_items", []))


def test_payroll_templates_crud_copy_apply_permissions():
    viewer = _actor_with("payroll.view")
    manager = _actor_with("payroll.view", "payroll.rules.manage")

    with pytest.raises(PermissionError):
        pr.save_payroll_template({"title": "بدون مجوز", "rules": []}, user=viewer)

    template = pr.save_payroll_template(
        {
            "title": "الگوی پایه",
            "rules": [
                {
                    "rule_code": "TPL-FIX",
                    "title": "ثابت الگو",
                    "category": "earning",
                    "rule_type": "fixed",
                    "fixed_amount": 750_000,
                }
            ],
        },
        user=manager,
    )
    assert template["rules_count"] == 1
    assert pr.get_payroll_template(template["id"], user=viewer)["title"] == "الگوی پایه"

    copied = pr.copy_payroll_template(template["id"], title="کپی الگو", user=manager)
    assert copied["title"] == "کپی الگو"
    assert copied["rules"][0]["rule_code"] == "TPL-FIX"
    assert copied["id"] != template["id"]

    first = pr.apply_payroll_template(template["id"], user=manager)
    assert first["count"] == 1
    assert first["applied"][0]["updated"] is False
    assert any(rule["rule_code"] == "TPL-FIX" for rule in pr.list_payroll_rules(user=manager))

    second = pr.apply_payroll_template(template["id"], user=manager)
    assert second["applied"][0]["updated"] is True
    assert len([rule for rule in pr.list_payroll_rules(include_inactive=True, user=manager) if rule["rule_code"] == "TPL-FIX"]) == 1

    assert pr.delete_payroll_template(template["id"], user=manager) is True
    assert pr.get_payroll_template(template["id"], user=manager) is None
