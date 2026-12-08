"""تست‌های ماژول وام و مساعده: جدول اقساط، کسر خودکار از فیش و تسویه."""

import json

import pytest

from electrocalc.data.database import get_connection, init_db
from electrocalc.core import payroll as pr


TEST_CONFIG = {
    "country": "IR",
    "year": 1403,
    "title": "تنظیمات آزمون وام",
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
    db_file = tmp_path / "test_payroll_loans.db"
    monkeypatch.setattr("electrocalc.data.database.DB_FILE", db_file)
    monkeypatch.setattr("electrocalc.utils.paths.db_path", lambda: db_file)
    monkeypatch.setattr("electrocalc.core.payroll.exports_dir", lambda: tmp_path)
    init_db()
    yield db_file


def _configure():
    return pr.save_payroll_config(dict(TEST_CONFIG), user="system")


def _employee(**overrides):
    data = {
        "personnel_code": "EMP-LOAN",
        "full_name": "کارمند وام",
        "department": "فنی",
        "employment_type": "full_time",
        "base_salary": 20_000_000,
    }
    data.update(overrides)
    return pr.create_employee(data, user="admin")


def _actor_with(*permission_keys):
    from electrocalc.auth import permissions as perm_module

    username = "loan_" + "_".join(key.replace(".", "_") for key in permission_keys)[:60]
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


def _audit_actions():
    conn = get_connection()
    try:
        return {
            row["action"]
            for row in conn.execute("SELECT DISTINCT action FROM audit_log").fetchall()
        }
    finally:
        conn.close()


def test_create_loan_schedule_validation_and_balance():
    emp = _employee(personnel_code="EMP-L1")

    loan = pr.create_loan(
        {
            "employee_id": emp["id"],
            "loan_type": "loan",
            "title": "وام مسکن",
            "principal": 1_200_000,
            "installment_count": 3,
            "first_due_date": "2024-04-01",
        },
        user="admin",
    )
    assert loan["status"] == "active"
    assert loan["installment_count"] == 3
    installments = loan["installments"]
    assert [i["installment_no"] for i in installments] == [1, 2, 3]
    assert [i["due_date"] for i in installments] == ["2024-04-01", "2024-05-01", "2024-06-01"]
    assert all(i["amount"] == pytest.approx(400_000.0) for i in installments)
    assert sum(i["amount"] for i in installments) == pytest.approx(1_200_000.0)
    assert loan["outstanding"] == pytest.approx(1_200_000.0)

    # قسط آخر باقی‌مانده رُند را جذب می‌کند.
    rounded = pr.create_loan(
        {
            "employee_id": emp["id"],
            "loan_type": "advance",
            "title": "مساعده",
            "principal": 100_000,
            "installment_count": 3,
            "first_due_date": "2024-07-01",
        },
        user="admin",
    )
    amounts = [i["amount"] for i in rounded["installments"]]
    assert sum(amounts) == pytest.approx(100_000.0)
    assert amounts[-1] != amounts[0]

    balance = pr.get_employee_loan_balance(emp["id"], on_date="2024-04-15", user="admin")
    assert balance["outstanding"] == pytest.approx(1_300_000.0)
    assert balance["open_installments"] == 6
    assert balance["next_due_date"] == "2024-04-01"
    assert balance["next_due_amount"] == pytest.approx(400_000.0)
    assert balance["active_loans"] == 2

    listed = pr.list_loans(employee_id=emp["id"], user="admin")
    assert len(listed) == 2
    assert {l["loan_type"] for l in listed} == {"loan", "advance"}

    # خطاهای اعتبارسنجی
    with pytest.raises(ValueError):
        pr.create_loan({"principal": 1000, "installment_count": 1}, user="admin")
    with pytest.raises(ValueError):
        pr.create_loan({"employee_id": emp["id"], "principal": 1000, "installment_count": 0}, user="admin")
    with pytest.raises(ValueError):
        pr.create_loan({"employee_id": emp["id"], "principal": -5, "installment_count": 1}, user="admin")
    with pytest.raises(ValueError):
        pr.create_loan({"employee_id": emp["id"], "loan_type": "bonus", "principal": 1000, "installment_count": 1}, user="admin")
    with pytest.raises(ValueError):
        pr.create_loan({"employee_id": emp["id"], "principal": 1000, "installment_count": 1, "first_due_date": "1403/01/01"}, user="admin")
    with pytest.raises(ValueError):
        pr.create_loan({"employee_id": 99999, "principal": 1000, "installment_count": 1}, user="admin")


def test_loan_permissions_and_audit():
    emp = _employee(personnel_code="EMP-L2")
    pr.create_loan(
        {"employee_id": emp["id"], "principal": 500_000, "installment_count": 2,
         "first_due_date": "2024-05-01"},
        user="admin",
    )

    nobody = _actor_with()
    for call in (
        lambda: pr.list_loans(user=nobody),
        lambda: pr.get_loan(1, user=nobody),
        lambda: pr.create_loan({"employee_id": emp["id"], "principal": 1, "installment_count": 1}, user=nobody),
        lambda: pr.record_loan_payment(1, user=nobody),
        lambda: pr.loan_summary(user=nobody),
    ):
        with pytest.raises(PermissionError):
            call()

    viewer = _actor_with("payroll.view")
    assert len(pr.list_loans(user=viewer)) == 1
    assert pr.get_employee_loan_balance(emp["id"], user=viewer)["outstanding"] == pytest.approx(500_000.0)
    assert pr.loan_summary(user=viewer)["active_loans"] == 1
    with pytest.raises(PermissionError):
        pr.create_loan({"employee_id": emp["id"], "principal": 1, "installment_count": 1}, user=viewer)
    with pytest.raises(PermissionError):
        pr.settle_loan(1, user=viewer)

    manager = _actor_with("payroll.loans.manage")
    new_loan = pr.create_loan(
        {"employee_id": emp["id"], "loan_type": "advance", "principal": 200_000,
         "installment_count": 1, "first_due_date": "2024-06-01"},
        user=manager,
    )
    assert new_loan["loan_type"] == "advance"

    actions = _audit_actions()
    assert "payroll_loan_create" in actions


def test_auto_deduction_settlement_and_manual_override():
    _configure()
    emp = _employee(personnel_code="EMP-L3")
    loan = pr.create_loan(
        {"employee_id": emp["id"], "principal": 3_000_000, "installment_count": 3,
         "first_due_date": "2024-04-01", "title": "وام سه‌قسطه"},
        user="admin",
    )
    inst_ids = [i["id"] for i in loan["installments"]]

    # فروردین ۱۴۰۳ = ۲۰۲۴-۰۳-۲۰ تا ۲۰۲۴-۰۴-۱۹ → فقط قسط اول سررسید است.
    run1 = pr.create_payroll_run("فروردین", 1403, 1, created_by="admin")
    slip1 = pr.save_slip_in_run(run1["id"], emp["id"], {"worked_days": 30}, user="admin")
    assert slip1["loan_deduction"] == pytest.approx(1_000_000.0)
    assert slip1["total_deductions"] > slip1["employee_insurance"] + slip1["tax_amount"]
    detail = pr.get_slip(slip1["id"])
    assert detail["loan_installments"] and detail["loan_installments"][0]["installment_id"] == inst_ids[0]

    pr.approve_payroll_run(run1["id"], approved_by="admin", user="admin")
    pr.mark_payroll_run_paid(run1["id"], payment_date="2024-04-20", user="admin")

    paid_inst = pr.get_loan(loan["id"], user="admin")["installments"]
    assert paid_inst[0]["status"] == "paid"
    assert paid_inst[0]["paid_amount"] == pytest.approx(1_000_000.0)
    assert paid_inst[0]["payroll_run_id"] == run1["id"]
    assert paid_inst[0]["payroll_slip_id"] == slip1["id"]
    assert pr.get_loan(loan["id"], user="admin")["status"] == "active"
    assert pr.get_employee_loan_balance(emp["id"], user="admin")["outstanding"] == pytest.approx(2_000_000.0)

    # اردیبهشت ۱۴۰۳ → قسط دوم.
    run2 = pr.create_payroll_run("اردیبهشت", 1403, 2, created_by="admin")
    slip2 = pr.save_slip_in_run(run2["id"], emp["id"], {"worked_days": 30}, user="admin")
    assert slip2["loan_deduction"] == pytest.approx(1_000_000.0)
    pr.approve_payroll_run(run2["id"], approved_by="admin", user="admin")
    pr.mark_payroll_run_paid(run2["id"], user="admin")

    # خرداد ۱۴۰۳ → قسط سوم و تکمیل وام.
    run3 = pr.create_payroll_run("خرداد", 1403, 3, created_by="admin")
    slip3 = pr.save_slip_in_run(run3["id"], emp["id"], {"worked_days": 30}, user="admin")
    assert slip3["loan_deduction"] == pytest.approx(1_000_000.0)
    pr.approve_payroll_run(run3["id"], approved_by="admin", user="admin")
    pr.mark_payroll_run_paid(run3["id"], user="admin")

    final = pr.get_loan(loan["id"], user="admin")
    assert final["status"] == "completed"
    assert all(i["status"] == "paid" for i in final["installments"])
    balance = pr.get_employee_loan_balance(emp["id"], user="admin")
    assert balance["outstanding"] == 0.0
    assert balance["active_loans"] == 0


def test_overdue_installments_catch_up_and_manual_override():
    _configure()
    emp = _employee(personnel_code="EMP-L4")
    # دو قسط با سررسیدهای گذشته نسبت به دوره خرداد.
    loan = pr.create_loan(
        {"employee_id": emp["id"], "principal": 2_000_000, "installment_count": 2,
         "first_due_date": "2024-04-01", "title": "وام معوق"},
        user="admin",
    )
    inst_ids = [i["id"] for i in loan["installments"]]

    # فقط دوره خرداد ۱۴۰۳ ساخته می‌شود؛ هر دو قسط سررسید گذشته‌اند → catch-up.
    run = pr.create_payroll_run("خرداد", 1403, 3, created_by="admin")
    slip = pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 30}, user="admin")
    assert slip["loan_deduction"] == pytest.approx(2_000_000.0)
    detail = pr.get_slip(slip["id"])
    assert {a["installment_id"] for a in detail["loan_installments"]} == set(inst_ids)

    # فیش دوم با مقدار دستی: کسر دستی جایگزین می‌شود و اقساط لینک نمی‌شوند.
    emp2 = _employee(personnel_code="EMP-L5")
    loan2 = pr.create_loan(
        {"employee_id": emp2["id"], "principal": 900_000, "installment_count": 1,
         "first_due_date": "2024-04-01", "title": "وام دستی"},
        user="admin",
    )
    run_b = pr.create_payroll_run("تیر", 1403, 4, created_by="admin")
    slip_b = pr.save_slip_in_run(
        run_b["id"], emp2["id"], {"worked_days": 30, "loan_deduction": 500_000}, user="admin"
    )
    assert slip_b["loan_deduction"] == pytest.approx(500_000.0)
    assert pr.get_slip(slip_b["id"])["loan_installments"] == []
    pr.approve_payroll_run(run_b["id"], approved_by="admin", user="admin")
    pr.mark_payroll_run_paid(run_b["id"], user="admin")
    # قسط هنوز باز است چون کسر دستی انجامید.
    assert pr.get_loan(loan2["id"], user="admin")["installments"][0]["status"] == "pending"


def test_manual_payment_partial_settle_cancel_update_delete():
    emp = _employee(personnel_code="EMP-L6")
    loan = pr.create_loan(
        {"employee_id": emp["id"], "principal": 1_000_000, "installment_count": 2,
         "first_due_date": "2024-05-01", "title": "وام پرداخت دستی"},
        user="admin",
    )
    inst = loan["installments"][0]

    # پرداخت جزئی دستی
    pr.record_loan_payment(inst["id"], amount=400_000, payment_date="2024-05-05",
                           payment_ref="CHQ-1", user="admin")
    detail = pr.get_loan(loan["id"], user="admin")
    first = detail["installments"][0]
    assert first["status"] == "partial"
    assert first["paid_amount"] == pytest.approx(400_000.0)
    assert detail["outstanding"] == pytest.approx(600_000.0)

    # مبلغ بیش از مانده مجاز نیست
    with pytest.raises(ValueError):
        pr.record_loan_payment(inst["id"], amount=700_000, user="admin")

    # تکمیل همان قسط
    pr.record_loan_payment(inst["id"], user="admin")
    detail = pr.get_loan(loan["id"], user="admin")
    assert detail["installments"][0]["status"] == "paid"
    assert detail["outstanding"] == pytest.approx(500_000.0)

    # ویرایش عنوان مجاز است؛ تغییر اصل بعد از پرداخت مجاز نیست.
    updated = pr.update_loan(loan["id"], {"title": "عنوان جدید", "notes": "یادداشت"}, user="admin")
    assert updated["title"] == "عنوان جدید"
    with pytest.raises(PermissionError):
        pr.update_loan(loan["id"], {"principal": 2_000_000, "installment_count": 4}, user="admin")
    with pytest.raises(PermissionError):
        pr.delete_loan(loan["id"], user="admin")

    # تسویه کامل زودهنگام قسط دوم
    pr.settle_loan(loan["id"], payment_ref="SETTLE-ALL", user="admin")
    done = pr.get_loan(loan["id"], user="admin")
    assert done["status"] == "completed"
    assert all(i["status"] == "paid" for i in done["installments"])
    assert pr.get_employee_loan_balance(emp["id"], user="admin")["outstanding"] == 0.0


def test_cancel_and_delete_unpaid_loan():
    emp = _employee(personnel_code="EMP-L7")
    loan = pr.create_loan(
        {"employee_id": emp["id"], "principal": 800_000, "installment_count": 4,
         "first_due_date": "2024-05-01"},
        user="admin",
    )
    cancelled = pr.cancel_loan(loan["id"], user="admin")
    assert cancelled["status"] == "cancelled"
    assert all(i["status"] == "cancelled" for i in cancelled["installments"])
    assert pr.get_employee_loan_balance(emp["id"], user="admin")["outstanding"] == 0.0
    with pytest.raises(PermissionError):
        pr.cancel_loan(loan["id"], user="admin")

    # وام تسویه‌نشده قابل حذف است.
    loan2 = pr.create_loan(
        {"employee_id": emp["id"], "principal": 100_000, "installment_count": 1,
         "first_due_date": "2024-06-01"},
        user="admin",
    )
    assert pr.delete_loan(loan2["id"], user="admin") is True
    assert pr.get_loan(loan2["id"], user="admin") is None

    # بازسازی جدول برای وام جدید و جلوگیری از حذف بعد از پرداخت
    loan3 = pr.create_loan(
        {"employee_id": emp["id"], "principal": 300_000, "installment_count": 1,
         "first_due_date": "2024-05-01"},
        user="admin",
    )
    pr.record_loan_payment(loan3["installments"][0]["id"], user="admin")
    with pytest.raises(PermissionError):
        pr.delete_loan(loan3["id"], user="admin")

    due = pr.get_due_loan_installments(employee_id=emp["id"], due_before="2024-12-31", user="admin")
    assert due == []


def test_loan_installments_detail_survives_slip_json_roundtrip():
    _configure()
    emp = _employee(personnel_code="EMP-L8")
    pr.create_loan(
        {"employee_id": emp["id"], "principal": 600_000, "installment_count": 2,
         "first_due_date": "2024-04-01"},
        user="admin",
    )
    run = pr.create_payroll_run("فروردین", 1403, 1, created_by="admin")
    slip = pr.save_slip_in_run(run["id"], emp["id"], {}, user="admin")
    stored = pr.get_slip(slip["id"])
    conn = get_connection()
    try:
        raw = json.loads(
            conn.execute(
                "SELECT items_detail_json FROM payroll_slips WHERE id = ?", (slip["id"],)
            ).fetchone()["items_detail_json"]
        )
    finally:
        conn.close()
    assert raw["loan_installments"]
    assert stored["loan_installments"][0]["amount"] == pytest.approx(300_000.0)
