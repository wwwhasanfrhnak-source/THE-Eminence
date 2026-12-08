"""تست‌های ماژول مرخصی/غیبت/مأموریت: درخواست، مانده، حضور و اتصال به حقوق."""

import pytest

from electrocalc.data.database import get_connection, init_db
from electrocalc.core import payroll as pr


TEST_CONFIG = {
    "country": "IR",
    "year": 1403,
    "title": "تنظیمات آزمون مرخصی",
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
    db_file = tmp_path / "test_payroll_leave.db"
    monkeypatch.setattr("electrocalc.data.database.DB_FILE", db_file)
    monkeypatch.setattr("electrocalc.utils.paths.db_path", lambda: db_file)
    monkeypatch.setattr("electrocalc.core.payroll.exports_dir", lambda: tmp_path)
    init_db()
    yield db_file


def _configure():
    return pr.save_payroll_config(dict(TEST_CONFIG), user="system")


def _employee(**overrides):
    data = {
        "personnel_code": "EMP-LEAVE",
        "full_name": "کارمند مرخصی",
        "department": "فنی",
        "employment_type": "full_time",
        "base_salary": 30_000_000,
    }
    data.update(overrides)
    return pr.create_employee(data, user="admin")


def _actor_with(*permission_keys):
    from electrocalc.auth import permissions as perm_module

    username = "leave_" + "_".join(key.replace(".", "_") for key in permission_keys)[:60]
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


def _attendance(employee_id, work_date):
    rows = pr.list_attendance_records(
        employee_id=employee_id,
        start_date=work_date,
        end_date=work_date,
        user="admin",
    )
    return rows[0] if rows else None


def test_create_approve_leave_writes_attendance_and_balance():
    emp = _employee(personnel_code="EMP-LV1")
    pr.set_leave_balance(
        {"employee_id": emp["id"], "leave_type": "annual",
         "year": 1403, "entitled_days": 10},
        user="admin",
    )

    req = pr.create_leave_request(
        {
            "employee_id": emp["id"],
            "leave_type": "annual",
            "title": "مرخصی عید",
            "start_date": "2024-04-01",
            "end_date": "2024-04-05",
            "reason": "سفر خانوادگی",
        },
        user="admin",
    )
    assert req["status"] == "pending"
    assert req["days"] == pytest.approx(5.0)
    assert req["hours"] == pytest.approx(40.0)
    assert req["leave_type_label"] == "مرخصی استحقاقی"

    # قبل از تأیید روی حضور اثری ندارد.
    assert _attendance(emp["id"], "2024-04-01") is None

    approved = pr.approve_leave_request(req["id"], user="admin")
    assert approved["status"] == "approved"
    assert approved["applied_to_attendance"] == 1

    # هر ۵ روز رکورد حضور با ۸ ساعت مرخصی paid دارند.
    for offset in range(5):
        from datetime import date, timedelta
        day = (date(2024, 4, 1) + timedelta(days=offset)).isoformat()
        rec = _attendance(emp["id"], day)
        assert rec is not None
        assert rec["leave_hours"] == pytest.approx(8.0)
        assert rec["leave_type"] == "paid"
        assert rec["leave_request_id"] == req["id"]

    balances = pr.leave_balance_summary(employee_id=emp["id"], year=1403, user="admin")
    annual = next(b for b in balances if b["leave_type"] == "annual")
    assert annual["used_days"] == pytest.approx(5.0)
    assert annual["remaining_days"] == pytest.approx(5.0)


def test_unpaid_leave_reduces_pay_and_mission_writes_mission_hours():
    _configure()
    emp = _employee(personnel_code="EMP-LV2")

    unpaid = pr.create_leave_request(
        {"employee_id": emp["id"], "leave_type": "unpaid",
         "start_date": "2024-04-21", "end_date": "2024-04-23"},
        user="admin",
    )
    pr.approve_leave_request(unpaid["id"], user="admin")
    rec = _attendance(emp["id"], "2024-04-22")
    assert rec["leave_type"] == "unpaid"
    assert rec["leave_hours"] == pytest.approx(8.0)

    mission = pr.create_leave_request(
        {"employee_id": emp["id"], "leave_type": "mission",
         "title": "بازدید پروژه", "start_date": "2024-04-10",
         "end_date": "2024-04-11"},
        user="admin",
    )
    pr.approve_leave_request(mission["id"], user="admin")
    mrec = _attendance(emp["id"], "2024-04-10")
    assert mrec["mission_hours"] == pytest.approx(8.0)
    # مأموریت مانده استحقاقی ندارد؛ فقط مرخصی بدون حقوق مصرف کرده است.
    balances = pr.leave_balance_summary(employee_id=emp["id"], year=1403, user="admin")
    used = {b["leave_type"]: b["used_days"] for b in balances}
    assert used.get("unpaid") == pytest.approx(3.0)
    assert used.get("annual", 0) == 0
    assert used.get("mission", 0) == 0

    # دوره اردیبهشت ۱۴۰۳ = ۲۰۲۴-۰۴-۲۰ تا ۲۰۲۴-۰۵-۲۰: مرخصی بدون حقوق
    # (۲۱ تا ۲۳ آوریل) داخل این بازه است و نباید در کارکرد روزانه بیاید.
    pr.save_attendance_record(
        {"employee_id": emp["id"], "work_date": "2024-04-25",
         "worked_hours": 8},
        user="admin",
    )
    run2 = pr.create_payroll_run("اردیبهشت", 1403, 2, created_by="admin")
    slip2 = pr.save_slip_in_run(run2["id"], emp["id"], {}, user="admin")
    # فقط ۱ روز کارکرد واقعی؛ ۳ روز مرخصی بدون حقوق در worked_days نیامده.
    assert slip2["worked_days"] == pytest.approx(1.0)
    detail2 = pr.get_slip(slip2["id"])
    assert detail2["unpaid_leave_hours"] == pytest.approx(24.0)
    assert detail2["paid_leave_hours"] == pytest.approx(0.0)


def test_paid_leave_counts_toward_worked_days():
    _configure()
    emp = _employee(personnel_code="EMP-LV3")
    req = pr.create_leave_request(
        {"employee_id": emp["id"], "leave_type": "annual",
         "start_date": "2024-04-01", "end_date": "2024-04-05"},
        user="admin",
    )
    pr.approve_leave_request(req["id"], user="admin")
    # کارکرد واقعی ۱۰ روز در همان ماه + ۵ روز مرخصی با حقوق (بدون تداخل).
    work_days = [
        "2024-03-25", "2024-03-26", "2024-03-27", "2024-03-28", "2024-03-29",
        "2024-04-06", "2024-04-07", "2024-04-08", "2024-04-09", "2024-04-10",
    ]
    for day in work_days:
        pr.save_attendance_record(
            {"employee_id": emp["id"], "work_date": day,
             "worked_hours": 8},
            user="admin",
        )
    run = pr.create_payroll_run("فروردین", 1403, 1, created_by="admin")
    slip = pr.save_slip_in_run(run["id"], emp["id"], {}, user="admin")
    # ۱۰ روز کارکرد + ۵ روز مرخصی با حقوق = ۱۵ روز.
    assert slip["worked_days"] == pytest.approx(15.0)
    detail = pr.get_slip(slip["id"])
    assert detail["paid_leave_hours"] == pytest.approx(40.0)


def test_balance_limit_blocks_overuse_and_cancel_restores():
    emp = _employee(personnel_code="EMP-LV4")
    pr.set_leave_balance(
        {"employee_id": emp["id"], "leave_type": "annual",
         "year": 1403, "entitled_days": 5},
        user="admin",
    )
    req = pr.create_leave_request(
        {"employee_id": emp["id"], "leave_type": "annual",
         "start_date": "2024-04-01", "end_date": "2024-04-05"},
        user="admin",
    )
    pr.approve_leave_request(req["id"], user="admin")

    # درخواست دوم ۳ روزه از مانده ۰ → باید رد شود.
    req2 = pr.create_leave_request(
        {"employee_id": emp["id"], "leave_type": "annual",
         "start_date": "2024-05-01", "end_date": "2024-05-03"},
        user="admin",
    )
    with pytest.raises(PermissionError):
        pr.approve_leave_request(req2["id"], user="admin")

    # لغو درخواست اول → مانده و حضور برمی‌گردد.
    pr.cancel_leave_request(req["id"], user="admin")
    rec = _attendance(emp["id"], "2024-04-01")
    assert rec is None or rec["leave_hours"] == pytest.approx(0.0)
    annual = next(
        b for b in pr.leave_balance_summary(
            employee_id=emp["id"], year=1403, user="admin"
        ) if b["leave_type"] == "annual"
    )
    assert annual["used_days"] == pytest.approx(0.0)
    assert annual["remaining_days"] == pytest.approx(5.0)

    # حالا درخواست دوم قابل تأیید است.
    approved = pr.approve_leave_request(req2["id"], user="admin")
    assert approved["status"] == "approved"


def test_overlap_reject_hourly_and_validations():
    emp = _employee(personnel_code="EMP-LV5")
    pr.create_leave_request(
        {"employee_id": emp["id"], "leave_type": "mission",
         "start_date": "2024-04-01", "end_date": "2024-04-03"},
        user="admin",
    )
    with pytest.raises(ValueError):
        pr.create_leave_request(
            {"employee_id": emp["id"], "leave_type": "annual",
             "start_date": "2024-04-02", "end_date": "2024-04-04"},
            user="admin",
        )
    with pytest.raises(ValueError):
        pr.create_leave_request(
            {"employee_id": emp["id"], "leave_type": "unknown",
             "start_date": "2024-04-01", "end_date": "2024-04-02"},
            user="admin",
        )
    with pytest.raises(ValueError):
        pr.create_leave_request(
            {"employee_id": emp["id"], "leave_type": "annual",
             "start_date": "2024-04-10", "end_date": "2024-04-05"},
            user="admin",
        )

    # مرخصی ساعتی
    hourly = pr.create_leave_request(
        {"employee_id": emp["id"], "leave_type": "excuse",
         "start_date": "2024-04-10", "end_date": "2024-04-10",
         "is_hourly": True, "hours": 4},
        user="admin",
    )
    assert hourly["is_hourly"] == 1
    assert hourly["days"] == pytest.approx(0.5)
    pr.approve_leave_request(hourly["id"], user="admin")
    rec = _attendance(emp["id"], "2024-04-10")
    assert rec["leave_hours"] == pytest.approx(4.0)

    # رد درخواست
    pending = pr.create_leave_request(
        {"employee_id": emp["id"], "leave_type": "sick",
         "start_date": "2024-05-01", "end_date": "2024-05-02"},
        user="admin",
    )
    rejected = pr.reject_leave_request(pending["id"], reason="مدارک ناقص", user="admin")
    assert rejected["status"] == "rejected"
    assert rejected["rejection_reason"] == "مدارک ناقص"
    # درخواست ردشده قابل ویرایش/حذف نیست و اثر حضور ندارد.
    with pytest.raises(PermissionError):
        pr.update_leave_request(pending["id"], {"title": "x"}, user="admin")
    assert _attendance(emp["id"], "2024-05-01") is None


def test_leave_permissions_and_employee_history():
    emp = _employee(personnel_code="EMP-LV6")
    req = pr.create_leave_request(
        {"employee_id": emp["id"], "leave_type": "annual",
         "start_date": "2024-04-01", "end_date": "2024-04-02"},
        user="admin",
    )

    nobody = _actor_with()
    for call in (
        lambda: pr.list_leave_requests(user=nobody),
        lambda: pr.create_leave_request(
            {"employee_id": emp["id"], "leave_type": "annual",
             "start_date": "2024-06-01", "end_date": "2024-06-02"},
            user=nobody,
        ),
        lambda: pr.approve_leave_request(req["id"], user=nobody),
        lambda: pr.set_leave_balance(
            {"employee_id": emp["id"], "leave_type": "annual",
             "entitled_days": 5}, user=nobody,
        ),
    ):
        with pytest.raises(PermissionError):
            call()

    viewer = _actor_with("payroll.view")
    assert len(pr.list_leave_requests(user=viewer)) == 1
    history = pr.list_leave_requests(employee_id=emp["id"], user=viewer)
    assert history[0]["id"] == req["id"]
    with pytest.raises(PermissionError):
        pr.approve_leave_request(req["id"], user=viewer)

    manager = _actor_with("payroll.leave.manage")
    approved = pr.approve_leave_request(req["id"], user=manager)
    assert approved["status"] == "approved"
    assert approved["approved_by"] == manager["username"]
