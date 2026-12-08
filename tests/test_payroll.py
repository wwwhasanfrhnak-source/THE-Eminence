"""تست‌های واحد برای ماژول حقوق و دستمزد (Payroll)."""

import os

import pytest

from electrocalc.data.database import init_db
from electrocalc.core import payroll as pr


# نرخ‌ها و پله‌های زیر فقط «داده آزمون» هستند و هیچ ادعای قانونی ندارند.
TEST_CONFIG = {
    "country": "IR",
    "year": 1403,
    "title": "تنظیمات آزمون",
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
    """تنظیم دیتابیس موقت برای تست‌ها."""
    db_file = tmp_path / "test_payroll.db"
    monkeypatch.setattr("electrocalc.data.database.DB_FILE", db_file)
    monkeypatch.setattr("electrocalc.utils.paths.db_path", lambda: db_file)
    monkeypatch.setattr("electrocalc.core.payroll.exports_dir", lambda: tmp_path)
    init_db()
    yield db_file


def _configure():
    return pr.save_payroll_config(dict(TEST_CONFIG), user="system")


def _superadmin():
    return {"username": "root", "role": "admin", "is_superadmin": 1}


def _limited_user():
    return {"username": "limited_payroll_user", "role": "viewer", "is_superadmin": 0}


def _employee(**overrides):
    data = {
        "personnel_code": "EMP-1001",
        "full_name": "علی رضایی",
        "national_id": "0012345678",
        "job_title": "مهندس برق",
        "department": "فنی",
        "base_salary": 20_000_000,
        "bank_name": "ملت",
        "bank_account": "6104337711223344",
    }
    data.update(overrides)
    return pr.create_employee(data, user="admin")


def test_tax_calculation():
    """تست محاسبه پله‌ای و دقیق مالیات حقوق."""
    brackets = [
        {"min": 0, "max": 120_000_000, "rate": 0.0},
        {"min": 120_000_000, "max": 165_000_000, "rate": 0.10},
        {"min": 165_000_000, "max": 270_000_000, "rate": 0.15},
    ]
    exemption = 120_000_000

    assert pr.calculate_tax(100_000_000, brackets, exemption) == 0.0
    assert pr.calculate_tax(120_000_000, brackets, exemption) == 0.0
    assert pr.calculate_tax(140_000_000, brackets, exemption) == 2_000_000.0


def test_payroll_config_requires_explicit_setup():
    """هیچ نرخ قانونی‌ای نباید به‌صورت خودکار ساخته شود."""
    with pytest.raises(ValueError):
        pr.get_payroll_config("IR", 1403)

    cfg = _configure()
    assert cfg["country"] == "IR"
    assert cfg["year"] == 1403
    assert cfg["employee_insurance_rate"] == 0.07
    assert cfg["tax_exemption_monthly"] == 100_000_000
    assert len(cfg["tax_brackets"]) == 3


def test_payroll_config_validation():
    bad_rate = dict(TEST_CONFIG)
    bad_rate["employee_insurance_rate"] = 1.5
    with pytest.raises(ValueError):
        pr.save_payroll_config(bad_rate, user="system")

    bad_exemption = dict(TEST_CONFIG)
    bad_exemption["tax_exemption_monthly"] = -1
    with pytest.raises(ValueError):
        pr.save_payroll_config(bad_exemption, user="system")


def test_employee_crud_including_phone():
    """تست ایجاد، ویرایش، بازیابی و حذف پرونده پرسنلی."""
    emp = _employee(phone="09120000000")
    assert emp["id"] is not None
    assert emp["full_name"] == "علی رضایی"
    assert emp["phone"] == "09120000000"
    assert emp["base_salary"] == 20_000_000

    fetched = pr.get_employee(emp["id"])
    assert fetched["personnel_code"] == "EMP-1001"

    employees = pr.list_employees(search="رضایی")
    assert len(employees) == 1

    updated_data = {
        "personnel_code": "EMP-1001",
        "full_name": "علی رضایی حسینی",
        "phone": "09121111111",
        "base_salary": 21_000_000,
    }
    updated = pr.update_employee(emp["id"], updated_data, user="admin")
    assert updated["full_name"] == "علی رضایی حسینی"
    assert updated["phone"] == "09121111111"

    assert pr.delete_employee(emp["id"], user="admin") is True
    assert pr.get_employee(emp["id"]) is None


def test_payroll_run_and_slip_calculation_exact():
    """محاسبه فیش باید دقیقاً مطابق فرمول مستند باشد."""
    _configure()
    emp = _employee(
        personnel_code="EMP-2002",
        full_name="مریم احمدی",
        base_salary=15_000_000,
        job_title="طراح مدار",
    )

    run = pr.create_payroll_run("فروردین ۱۴۰۳", 1403, 1, created_by="admin")
    assert run["status"] == "draft"

    slip_data = {
        "worked_days": 30,
        "overtime_hours": 10,
        "housing_allowance": 900_000,
        "food_allowance": 1_400_000,
        "child_allowance": 0,
        "other_allowances": 500_000,
        "advance_deduction": 1_000_000,
        "loan_deduction": 0,
        "other_deductions": 0,
    }
    slip = pr.save_slip_in_run(run["id"], emp["id"], slip_data, user="admin")

    # 15,000,000 / 176 * 10 * 1.4 = 1,193,181.82
    assert slip["overtime_amount"] == pytest.approx(1_193_181.82, abs=0.01)
    assert slip["gross_salary"] == pytest.approx(18_993_181.82, abs=0.01)
    assert slip["employee_insurance"] == pytest.approx(1_211_000.0, abs=0.01)
    assert slip["employer_insurance"] == pytest.approx(3_979_000.0, abs=0.01)
    assert slip["tax_amount"] == 0.0
    assert slip["total_deductions"] == pytest.approx(2_211_000.0, abs=0.01)
    assert slip["net_salary"] == pytest.approx(16_782_181.82, abs=0.01)

    updated_run = pr.get_payroll_run(run["id"])
    assert updated_run["total_gross"] == pytest.approx(slip["gross_salary"], abs=0.01)
    assert updated_run["total_net"] == pytest.approx(slip["net_salary"], abs=0.01)


def test_duplicate_period_rejected():
    pr.create_payroll_run("دوره اول", 1403, 5, created_by="admin")
    with pytest.raises(ValueError):
        pr.create_payroll_run("دوره تکراری", 1403, 5, created_by="admin")


def test_duplicate_personnel_code_rejected():
    _employee(personnel_code="EMP-DUP")
    with pytest.raises(ValueError):
        pr.create_employee(
            {"personnel_code": "EMP-DUP", "full_name": "شخص تکراری"},
            user="admin",
        )


def test_duplicate_period_rejected_by_database_constraint():
    """حتی با دور زدن سرویس، دیتابیس نباید دوره تکراری سال/ماه را بپذیرد."""
    import sqlite3

    from electrocalc.data.database import get_connection

    pr.create_payroll_run("دوره اول", 1403, 7, created_by="admin")
    conn = get_connection()
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO payroll_runs "
                "(period_name, year, month, status, created_by, created_at) "
                "VALUES (?, ?, ?, 'draft', ?, ?)",
                ("تکراری", 1403, 7, "admin", "2024-01-01T00:00:00"),
            )
    finally:
        conn.close()


def test_locked_period_blocks_changes():
    _configure()
    emp = _employee()
    run = pr.create_payroll_run("اردیبهشت ۱۴۰۳", 1403, 2, created_by="admin")
    pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 30}, user="admin")

    approved = pr.approve_payroll_run(run["id"], approved_by="manager")
    assert approved["status"] == "approved"

    with pytest.raises(PermissionError):
        pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 29}, user="admin")
    with pytest.raises(PermissionError):
        pr.delete_payroll_run(run["id"], user="admin")
    with pytest.raises(PermissionError):
        pr.approve_payroll_run(run["id"], approved_by="manager")

    paid = pr.mark_payroll_run_paid(run["id"], payment_ref="TRX-1", user="admin")
    assert paid["status"] == "paid"
    with pytest.raises(PermissionError):
        pr.mark_payroll_run_paid(run["id"], payment_ref="TRX-2", user="admin")


def test_approve_requires_at_least_one_slip():
    run = pr.create_payroll_run("خالی", 1403, 3, created_by="admin")
    with pytest.raises(ValueError):
        pr.approve_payroll_run(run["id"], approved_by="manager")


def test_service_layer_permissions_enforced():
    """کاربر بدون مجوز باید در لایه سرویس رد شود، نه فقط در UI."""
    limited = _limited_user()
    with pytest.raises(PermissionError):
        pr.create_employee({"personnel_code": "X1", "full_name": "بدون مجوز"}, user=limited)
    with pytest.raises(PermissionError):
        pr.create_payroll_run("بدون مجوز", 1403, 4, created_by="limited", user=limited)
    with pytest.raises(PermissionError):
        pr.save_payroll_config(dict(TEST_CONFIG), user=limited)

    root = _superadmin()
    emp = pr.create_employee(
        {"personnel_code": "X2", "full_name": "مدیر اصلی"}, user=root
    )
    assert emp["personnel_code"] == "X2"
    assert pr.create_payroll_run("مجاز", 1403, 4, created_by="root", user=root)


def test_partial_employee_update_preserves_other_fields():
    """ویرایش از فرم UI نباید فیلدهای ارسال‌نشده را پاک کند."""
    emp = pr.create_employee(
        {
            "personnel_code": "EMP-PART",
            "full_name": "پارسا",
            "daily_rate": 700_000,
            "hourly_rate": 90_000,
            "employment_type": "contract",
            "iban": "IR000000000000000000000000",
            "tax_country": "IR",
            "tax_year": 1404,
            "status": "active",
        },
        user="admin",
    )
    updated = pr.update_employee(
        emp["id"],
        {"personnel_code": "EMP-PART", "full_name": "پارسا احمدی"},
        user="admin",
    )
    assert updated["full_name"] == "پارسا احمدی"
    assert updated["daily_rate"] == 700_000
    assert updated["hourly_rate"] == 90_000
    assert updated["employment_type"] == "contract"
    assert updated["iban"] == "IR000000000000000000000000"
    assert updated["tax_year"] == 1404
    assert updated["status"] == "active"


def test_employee_archive_preserves_slip_history():
    _configure()
    emp = _employee(personnel_code="EMP-HIST")
    run = pr.create_payroll_run("حفظ سابقه", 1403, 6, created_by="admin")
    slip = pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 30}, user="admin")

    assert pr.delete_employee(emp["id"], user="admin") is True
    archived = pr.get_employee(emp["id"])
    assert archived is not None
    assert archived["status"] == "archived"
    assert pr.get_slip(slip["id"]) is not None
    history = pr.get_employee_slip_history(emp["id"])
    assert len(history) == 1


def _actor_with(*permission_keys):
    """ساخت کاربر واقعی با مجموعه مجوز مشخص در دیتابیس موقت."""
    from electrocalc.auth import permissions as perm_module
    from electrocalc.data.database import get_connection

    username = "perm_" + "_".join(
        key.replace(".", "_") for key in permission_keys
    )[:60] or "perm_none"
    conn = get_connection()
    try:
        conn.execute(
            "DELETE FROM user_permissions WHERE username = ?", (username,)
        )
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
    return {
        "username": username,
        "role": "viewer",
        "is_superadmin": 0,
        "permissions_version": 1,
    }


def test_read_operations_require_payroll_view():
    """حتی مشاهده اطلاعات حقوق هم باید مجوز مستقل payroll.view داشته باشد."""
    _configure()
    emp = _employee(personnel_code="EMP-READ")
    run = pr.create_payroll_run("دوره خواندن", 1403, 8, created_by="admin")
    slip = pr.save_slip_in_run(
        run["id"], emp["id"], {"worked_days": 30}, user="admin"
    )

    forbidden = _actor_with()
    calls = [
        lambda: pr.get_payroll_config("IR", 1403, user=forbidden),
        lambda: pr.get_employee(emp["id"], user=forbidden),
        lambda: pr.list_employees(user=forbidden),
        lambda: pr.get_payroll_run(run["id"], user=forbidden),
        lambda: pr.list_payroll_runs(user=forbidden),
        lambda: pr.list_slips_for_run(run["id"], user=forbidden),
        lambda: pr.get_slip(slip["id"], user=forbidden),
        lambda: pr.payroll_summary(year=1403, user=forbidden),
        lambda: pr.list_payment_records(year=1403, user=forbidden),
        lambda: pr.get_employee_slip_history(emp["id"], user=forbidden),
    ]
    for call in calls:
        with pytest.raises(PermissionError):
            call()

    viewer = _actor_with("payroll.view")
    assert pr.get_payroll_config("IR", 1403, user=viewer)["year"] == 1403
    assert pr.get_employee(emp["id"], user=viewer)["id"] == emp["id"]
    assert len(pr.list_employees(user=viewer)) == 1
    assert pr.get_payroll_run(run["id"], user=viewer)["id"] == run["id"]
    assert len(pr.list_payroll_runs(user=viewer)) == 1
    assert len(pr.list_slips_for_run(run["id"], user=viewer)) == 1
    assert pr.get_slip(slip["id"], user=viewer)["id"] == slip["id"]
    assert pr.payroll_summary(year=1403, user=viewer)["runs"] == 1


def test_payroll_permission_matrix_blocks_cross_operation_access():
    """هر عملیات فقط با مجوز مستقل خودش انجام می‌شود؛ نه بیشتر."""
    _configure()
    emp = _employee(personnel_code="EMP-MATRIX")
    draft = pr.create_payroll_run("دوره ماتریس", 1403, 9, created_by="admin")
    pr.save_slip_in_run(
        draft["id"], emp["id"], {"worked_days": 30}, user="admin"
    )

    # مجوز پرسنل: فقط مدیریت پرونده پرسنلی.
    hr = _actor_with("payroll.employees.manage")
    assert pr.update_employee(
        emp["id"], {"personnel_code": emp["personnel_code"], "full_name": "ویرایش‌شده"},
        user=hr,
    )["full_name"] == "ویرایش‌شده"
    with pytest.raises(PermissionError):
        pr.create_payroll_run("ممنوع", 1403, 10, created_by="hr", user=hr)
    with pytest.raises(PermissionError):
        pr.save_slip_in_run(draft["id"], emp["id"], {"worked_days": 30}, user=hr)
    with pytest.raises(PermissionError):
        pr.approve_payroll_run(draft["id"], user=hr)
    with pytest.raises(PermissionError):
        pr.mark_payroll_run_paid(draft["id"], user=hr)
    with pytest.raises(PermissionError):
        pr.delete_payroll_run(draft["id"], user=hr)
    with pytest.raises(PermissionError):
        pr.save_payroll_config(dict(TEST_CONFIG), user=hr)
    with pytest.raises(PermissionError):
        pr.export_payslip_pdf(pr.list_slips_for_run(draft["id"])[0]["id"], user=hr)

    # مجوز ایجاد دوره: ایجاد مجاز، اما ویرایش/تأیید/پرداخت/حذف نه.
    creator = _actor_with("payroll.create")
    created = pr.create_payroll_run(
        "دوره ایجاد", 1403, 10, created_by="creator", user=creator
    )
    with pytest.raises(PermissionError):
        pr.save_slip_in_run(created["id"], emp["id"], {"worked_days": 30}, user=creator)
    with pytest.raises(PermissionError):
        pr.approve_payroll_run(created["id"], user=creator)
    with pytest.raises(PermissionError):
        pr.mark_payroll_run_paid(created["id"], user=creator)
    with pytest.raises(PermissionError):
        pr.delete_payroll_run(created["id"], user=creator)

    # مجوز ویرایش/فیش: ویرایش مجاز؛ تأیید، پرداخت و حذف نه.
    editor = _actor_with("payroll.edit")
    pr.save_slip_in_run(
        draft["id"], emp["id"], {"worked_days": 29}, user=editor
    )
    with pytest.raises(PermissionError):
        pr.approve_payroll_run(draft["id"], user=editor)
    with pytest.raises(PermissionError):
        pr.mark_payroll_run_paid(draft["id"], user=editor)
    with pytest.raises(PermissionError):
        pr.delete_payroll_run(draft["id"], user=editor)

    # مجوز تأیید فقط: تأیید مجاز؛ پرداخت نه.
    approver = _actor_with("payroll.approve")
    assert pr.approve_payroll_run(draft["id"], user=approver)["status"] == "approved"
    with pytest.raises(PermissionError):
        pr.mark_payroll_run_paid(draft["id"], user=approver)
    with pytest.raises(PermissionError):
        pr.save_slip_in_run(draft["id"], emp["id"], {"worked_days": 30}, user=approver)

    # مجوز پرداخت فقط: تأیید نه، پرداخت دوره تأییدشده بله.
    payer = _actor_with("payroll.pay")
    with pytest.raises(PermissionError):
        pr.approve_payroll_run(created["id"], user=payer)
    paid_run = pr.create_payroll_run("دوره پرداخت", 1403, 11, created_by="admin")
    pr.save_slip_in_run(paid_run["id"], emp["id"], {"worked_days": 30}, user="admin")
    pr.approve_payroll_run(paid_run["id"], user="admin")
    assert pr.mark_payroll_run_paid(
        paid_run["id"], payment_ref="TRX-MATRIX", user=payer
    )["status"] == "paid"

    # مجوز حذف فقط: حذف پیش‌نویس مجاز؛ تأیید/ویرایش نه.
    deleter = _actor_with("payroll.delete")
    removable = pr.create_payroll_run("دوره حذف", 1403, 12, created_by="admin")
    assert pr.delete_payroll_run(removable["id"], user=deleter) is True
    with pytest.raises(PermissionError):
        pr.approve_payroll_run(created["id"], user=deleter)
    with pytest.raises(PermissionError):
        pr.save_slip_in_run(created["id"], emp["id"], {"worked_days": 30}, user=deleter)

    # مجوز محاسبه: ایجاد/ویرایش محاسبات مجاز است، اما حذف خیر.
    calculator = _actor_with("payroll.calculate")
    calc_run = pr.create_payroll_run(
        "دوره محاسبه", 1403, 6, created_by="calculator", user=calculator
    )
    pr.save_slip_in_run(
        calc_run["id"], emp["id"], {"worked_days": 30}, user=calculator
    )
    with pytest.raises(PermissionError):
        pr.delete_payroll_run(calc_run["id"], user=calculator)

    # مجوز تنظیمات فقط: ذخیره تنظیمات مجاز؛ پرسنل/خروجی نه.
    config_editor = _actor_with("payroll.settings")
    assert pr.save_payroll_config(
        dict(TEST_CONFIG), user=config_editor
    )["year"] == 1403
    with pytest.raises(PermissionError):
        pr.create_employee(
            {"personnel_code": "NOAUTH", "full_name": "بدون مجوز"},
            user=config_editor,
        )
    with pytest.raises(PermissionError):
        pr.export_payroll_excel(paid_run["id"], user=config_editor)

    # مجوز خروجی فقط: PDF/Excel مجاز؛ ویرایش/تأیید نه.
    exporter = _actor_with("payroll.export")
    slip_id = pr.list_slips_for_run(paid_run["id"])[0]["id"]
    assert os.path.exists(pr.export_payslip_pdf(slip_id, user=exporter))
    assert os.path.exists(pr.export_payroll_excel(paid_run["id"], user=exporter))
    with pytest.raises(PermissionError):
        pr.save_slip_in_run(paid_run["id"], emp["id"], {"worked_days": 30}, user=exporter)
    with pytest.raises(PermissionError):
        pr.approve_payroll_run(paid_run["id"], user=exporter)

    # مدیر اصلی از تمام عملیات عبور می‌کند.
    root = _superadmin()
    assert pr.get_employee(emp["id"], user=root)["id"] == emp["id"]
    assert pr.list_payroll_runs(user=root)


def test_payroll_exports_and_reports(tmp_path):
    """تست تولید خروجی PDF/Excel و گزارش مدیریتی."""
    _configure()
    emp = _employee(personnel_code="EMP-3003", full_name="حسین کاظمی", base_salary=18_000_000)
    run = pr.create_payroll_run("خرداد ۱۴۰۳", 1403, 3, created_by="admin")
    slip = pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 30}, user="admin")

    pdf_path = pr.export_payslip_pdf(slip["id"])
    assert os.path.exists(pdf_path)
    assert pdf_path.endswith(".pdf")

    excel_path = pr.export_payroll_excel(run["id"])
    assert os.path.exists(excel_path)
    assert excel_path.endswith(".xlsx")

    summary = pr.payroll_summary(year=1403)
    assert summary["runs"] == 1
    assert summary["net"] == pytest.approx(slip["net_salary"], abs=0.01)
    assert summary["active_employees"] == 1
    assert summary["by_status"]["draft"] == 1


def test_salary_history_is_additive_and_effective():
    emp = _employee(personnel_code="EMP-HISTORY", base_salary=10_000_000)
    pr.record_employee_salary_change(
        emp["id"],
        {
            "effective_date": "2024-01-01",
            "base_salary": 12_000_000,
            "change_reason": "تغییر سالانه",
        },
        user="admin",
    )
    history = pr.get_employee_salary_history(emp["id"])
    assert len(history) == 1
    assert history[0]["base_salary"] == 12_000_000
    assert history[0]["change_reason"] == "تغییر سالانه"

    snapshot = pr._active_salary_history(emp, on_date="2024-02-01")
    assert snapshot["base_salary"] == 12_000_000
    assert pr._active_salary_history(emp, on_date="2023-12-31") is None


def test_payroll_rules_formula_permissions_and_slip_effect():
    _configure()
    emp = _employee(personnel_code="EMP-RULE", base_salary=10_000_000)
    rule = pr.save_payroll_rule(
        {
            "rule_code": "BONUS-PERCENT",
            "title": "پاداش آزمون",
            "category": "earning",
            "rule_type": "percentage",
            "percentage_rate": 0.10,
            "base_variable": "base_salary",
            "target_type": "employee",
            "target_value": str(emp["id"]),
            "is_taxable": True,
            "is_insurable": False,
        },
        user="admin",
    )
    assert rule["rule_code"] == "BONUS-PERCENT"

    run = pr.create_payroll_run("قواعد", 1403, 4, created_by="admin")
    slip = pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 30}, user="admin")
    assert slip["gross_salary"] == pytest.approx(11_000_000.0, abs=0.01)
    assert any(item["rule_code"] == "BONUS-PERCENT" for item in slip["rule_details"])

    forbidden = _actor_with()
    with pytest.raises(PermissionError):
        pr.save_payroll_rule(
            {"rule_code": "NOAUTH", "title": "بدون مجوز", "category": "earning"},
            user=forbidden,
        )


def test_attendance_and_shift_crud_permissions():
    emp = _employee(personnel_code="EMP-ATTEND", base_salary=10_000_000)
    record = pr.save_attendance_record(
        {
            "employee_id": emp["id"],
            "work_date": "2024-05-10",
            "worked_hours": 8,
            "overtime_hours": 2,
            "night_hours": 3,
            "holiday_hours": 1,
            "mission_hours": 0.5,
        },
        user="admin",
    )
    assert record["night_hours"] == 3
    assert len(pr.list_attendance_records(employee_id=emp["id"])) == 1

    # به‌روزرسانی همان کارمند/تاریخ باید رکورد قبلی را نگه دارد، نه تکثیر کند.
    updated = pr.save_attendance_record(
        {"employee_id": emp["id"], "work_date": "2024-05-10", "overtime_hours": 4},
        user="admin",
    )
    assert updated["id"] == record["id"]
    assert updated["overtime_hours"] == 4
    assert len(pr.list_attendance_records(employee_id=emp["id"])) == 1

    shift = pr.save_shift(
        {"title": "شیفت آزمون", "start_time": "08:00", "end_time": "16:00", "standard_hours": 8},
        user="admin",
    )
    assert shift["title"] == "شیفت آزمون"
    assert pr.delete_shift(shift["id"], user="admin") is True

    forbidden = _actor_with()
    with pytest.raises(PermissionError):
        pr.save_attendance_record(
            {"employee_id": emp["id"], "work_date": "2024-05-11"}, user=forbidden
        )
    with pytest.raises(PermissionError):
        pr.save_shift({"title": "بدون مجوز", "start_time": "08:00", "end_time": "16:00"}, user=forbidden)


def test_formula_validation_rejects_unsafe_expressions():
    with pytest.raises(ValueError):
        pr._validate_formula("__import__('os').system('echo bad')")
    with pytest.raises(ValueError):
        pr._safe_formula("base_salary / 0", {"base_salary": 10})
    assert pr._safe_formula("base_salary * 0.1 + 1000", {"base_salary": 10_000_000}) == 1_001_000.0
