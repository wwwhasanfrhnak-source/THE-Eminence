"""تست‌های کارگاه/پیمان/تخصیص کارکنان و گزارش هزینه حقوق."""

import pytest

from electrocalc.data.database import get_connection, init_db
from electrocalc.core import payroll as pr


TEST_CONFIG = {
    "country": "IR",
    "year": 1403,
    "title": "تنظیمات آزمون کارگاه",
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
    db_file = tmp_path / "test_payroll_workshops.db"
    monkeypatch.setattr("electrocalc.data.database.DB_FILE", db_file)
    monkeypatch.setattr("electrocalc.utils.paths.db_path", lambda: db_file)
    monkeypatch.setattr("electrocalc.core.payroll.exports_dir", lambda: tmp_path)
    init_db()
    yield db_file


def _configure():
    return pr.save_payroll_config(dict(TEST_CONFIG), user="system")


def _employee(**overrides):
    data = {
        "personnel_code": "EMP-WS",
        "full_name": "کارمند کارگاه",
        "base_salary": 30_000_000,
    }
    data.update(overrides)
    return pr.create_employee(data, user="admin")


def _actor_with(*permission_keys):
    from electrocalc.auth import permissions as perm_module

    username = "ws_" + "_".join(key.replace(".", "_") for key in permission_keys)[:60]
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


def test_workshop_and_contract_item_crud():
    ws = pr.save_workshop(
        {"code": "WS-1", "title": "کارگاه مرکزی", "location": "تهران"},
        user="admin",
    )
    assert ws["status"] == "active"
    assert len(pr.list_workshops(user="admin")) == 1

    item = pr.save_contract_item(
        {
            "workshop_id": ws["id"], "contract_no": "C-100",
            "title": "سیم‌کشی ساختمان A", "unit": "متر",
            "quantity": 500, "unit_price": 10_000,
            "start_date": "2024-04-01", "end_date": "2024-09-30",
        },
        user="admin",
    )
    assert item["workshop_title"] == "کارگاه مرکزی"
    assert item["total_amount"] == pytest.approx(5_000_000.0)
    assert len(pr.list_contract_items(workshop_id=ws["id"], user="admin")) == 1

    # خطاهای اعتبارسنجی
    with pytest.raises(ValueError):
        pr.save_workshop({"title": ""}, user="admin")
    with pytest.raises(ValueError):
        pr.save_contract_item({"title": "بدون کارگاه"}, user="admin")
    with pytest.raises(ValueError):
        pr.save_contract_item(
            {"workshop_id": 9999, "title": "x"}, user="admin"
        )

    # کارگاه دارای ردیف پیمان حذف نمی‌شود.
    with pytest.raises(PermissionError):
        pr.delete_workshop(ws["id"], user="admin")


def test_work_assignment_overlap_and_end():
    emp = _employee(personnel_code="EMP-W1")
    ws = pr.save_workshop({"title": "کارگاه دوم"}, user="admin")

    a1 = pr.assign_work(
        {
            "employee_id": emp["id"], "workshop_id": ws["id"],
            "start_date": "2024-04-01", "allocation_percent": 60,
        },
        user="admin",
    )
    assert a1["is_open"] is True
    assert a1["employee_name"]

    # تداخل با تخصیص باز → خطا
    with pytest.raises(ValueError):
        pr.assign_work(
            {"employee_id": emp["id"], "workshop_id": ws["id"],
             "start_date": "2024-05-01"},
            user="admin",
        )

    ended = pr.end_work_assignment(a1["id"], end_date="2024-06-30", user="admin")
    assert ended["end_date"] == "2024-06-30"

    # بعد از پایان، تخصیص جدید در بازه بعدی مجاز است.
    a2 = pr.assign_work(
        {"employee_id": emp["id"], "workshop_id": ws["id"],
         "start_date": "2024-07-01"},
        user="admin",
    )
    assert a2["id"] != a1["id"]

    active = pr.list_work_assignments(
        employee_id=emp["id"], active_on="2024-08-01", user="admin"
    )
    assert [a["id"] for a in active] == [a2["id"]]

    # ردیف پیمان نامرتبط با کارگاه انتخاب‌شده رد می‌شود.
    ws2 = pr.save_workshop({"title": "کارگاه سوم"}, user="admin")
    item2 = pr.save_contract_item(
        {"workshop_id": ws2["id"], "title": "پیمان B"}, user="admin"
    )
    emp2 = _employee(personnel_code="EMP-W2")
    with pytest.raises(ValueError):
        pr.assign_work(
            {"employee_id": emp2["id"], "workshop_id": ws["id"],
             "contract_item_id": item2["id"], "start_date": "2024-04-01"},
            user="admin",
        )


def test_workshop_payroll_report_with_allocation():
    _configure()
    emp = _employee(personnel_code="EMP-W3", base_salary=30_000_000)
    ws = pr.save_workshop({"title": "کارگاه گزارش"}, user="admin")
    pr.assign_work(
        {"employee_id": emp["id"], "workshop_id": ws["id"],
         "start_date": "2024-03-01", "allocation_percent": 50},
        user="admin",
    )

    run = pr.create_payroll_run("فروردین", 1403, 1, created_by="admin")
    slip = pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 30}, user="admin")
    pr.approve_payroll_run(run["id"], approved_by="admin", user="admin")

    report = pr.workshop_payroll_report(
        workshop_id=ws["id"], year=1403, month=1, user="admin"
    )
    assert report["rows"], "فیش باید در گزارش دیده شود"
    row = report["rows"][0]
    assert row["allocated_gross"] == pytest.approx(row["gross_salary"] * 0.5)
    assert report["total_gross"] == pytest.approx(row["gross_salary"] * 0.5)
    assert report["breakdown"][0]["workshop_title"] == "کارگاه گزارش"

    # فیلتر روی ردیف نامرتبط → خالی
    item = pr.save_contract_item(
        {"workshop_id": ws["id"], "title": "ردیف جدا"}, user="admin"
    )
    empty = pr.workshop_payroll_report(
        contract_item_id=item["id"], year=1403, month=1, user="admin"
    )
    assert empty["rows"] == []


def test_workshop_permissions():
    emp = _employee(personnel_code="EMP-W4")
    ws = pr.save_workshop({"title": "کارگاه مجوز"}, user="admin")
    pr.assign_work(
        {"employee_id": emp["id"], "workshop_id": ws["id"],
         "start_date": "2024-04-01"},
        user="admin",
    )

    nobody = _actor_with()
    for call in (
        lambda: pr.list_workshops(user=nobody),
        lambda: pr.save_workshop({"title": "x"}, user=nobody),
        lambda: pr.assign_work(
            {"employee_id": emp["id"], "workshop_id": ws["id"],
             "start_date": "2024-05-01"}, user=nobody,
        ),
        lambda: pr.workshop_payroll_report(year=1403, month=1, user=nobody),
    ):
        with pytest.raises(PermissionError):
            call()

    viewer = _actor_with("payroll.view")
    assert len(pr.list_workshops(user=viewer)) == 1
    assert len(pr.list_work_assignments(user=viewer)) == 1
    with pytest.raises(PermissionError):
        pr.save_workshop({"title": "y"}, user=viewer)

    manager = _actor_with("payroll.workshops.manage")
    ws2 = pr.save_workshop({"title": "کارگاه مدیر"}, user=manager)
    assert ws2["title"] == "کارگاه مدیر"
