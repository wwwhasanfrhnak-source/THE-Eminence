"""تست‌های پرونده پرسنلی: قرارداد، احکام، افراد تحت تکفل و سوابق استخدامی."""

import pytest

from electrocalc.data.database import get_connection, init_db
from electrocalc.core import payroll as pr


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_payroll_personnel.db"
    monkeypatch.setattr("electrocalc.data.database.DB_FILE", db_file)
    monkeypatch.setattr("electrocalc.utils.paths.db_path", lambda: db_file)
    init_db()
    yield db_file


def _employee(**overrides):
    data = {
        "personnel_code": "EMP-PF",
        "full_name": "کارمند پرونده",
        "base_salary": 25_000_000,
    }
    data.update(overrides)
    return pr.create_employee(data, user="admin")


def _actor_with(*permission_keys):
    from electrocalc.auth import permissions as perm_module

    username = "pf_" + "_".join(key.replace(".", "_") for key in permission_keys)[:60]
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


def test_employee_contracts_crud_and_validation():
    emp = _employee(personnel_code="EMP-C1")
    contract = pr.save_employee_contract(
        {
            "employee_id": emp["id"], "contract_no": "CTR-1",
            "contract_type": "temporary", "start_date": "2024-04-01",
            "end_date": "2025-03-31", "job_title": "برق‌کار",
        },
        user="admin",
    )
    assert contract["contract_type_label"] == "موقت"
    assert contract["status_label"] == "فعال"

    rows = pr.list_employee_contracts(employee_id=emp["id"], user="admin")
    assert len(rows) == 1

    # به‌روزرسانی بدون حذف
    updated = pr.save_employee_contract(
        {"id": contract["id"], "employee_id": emp["id"], "contract_type": "permanent",
         "status": "active"},
        user="admin",
    )
    assert updated["id"] == contract["id"]
    assert len(pr.list_employee_contracts(employee_id=emp["id"], user="admin")) == 1

    with pytest.raises(ValueError):
        pr.save_employee_contract({"employee_id": emp["id"], "contract_type": "bad"}, user="admin")
    with pytest.raises(ValueError):
        pr.save_employee_contract({"contract_type": "permanent"}, user="admin")  # بدون employee_id
    with pytest.raises(ValueError):
        pr.save_employee_contract(
            {"employee_id": 99999, "contract_type": "permanent"}, user="admin"
        )


def test_employee_decrees_and_history_link():
    emp = _employee(personnel_code="EMP-D1")
    decree = pr.save_employee_decree(
        {
            "employee_id": emp["id"], "decree_no": "H-100",
            "decree_type": "promotion", "title": "ارتقای شغلی",
            "issue_date": "2024-05-01", "effective_date": "2024-06-01",
            "record_history": True,
        },
        user="admin",
    )
    assert decree["decree_type_label"] == "ترفیع"

    history = pr.list_employee_history(employee_id=emp["id"], user="admin")
    assert len(history) == 1
    assert history[0]["event_type"] == "promotion"
    assert history[0]["decree_id"] == decree["id"]

    # حکم دوم بدون ثبت رویداد
    pr.save_employee_decree(
        {"employee_id": emp["id"], "decree_type": "other", "title": "سایر"},
        user="admin",
    )
    assert len(pr.list_employee_history(employee_id=emp["id"], user="admin")) == 1

    with pytest.raises(ValueError):
        pr.save_employee_decree({"employee_id": emp["id"], "decree_type": "bad"}, user="admin")
    with pytest.raises(ValueError):
        pr.save_employee_decree({"employee_id": emp["id"], "decree_type": "other"}, user="admin")


def test_employee_dependents_and_summary():
    emp = _employee(personnel_code="EMP-DEP")
    dep = pr.save_employee_dependent(
        {
            "employee_id": emp["id"], "full_name": "همسر کارمند",
            "relation": "spouse", "is_insured": True,
        },
        user="admin",
    )
    assert dep["relation_label"] == "همسر"
    assert dep["is_insured"] is True

    child = pr.save_employee_dependent(
        {"employee_id": emp["id"], "full_name": "فرزند", "relation": "child"},
        user="admin",
    )
    deps = pr.list_employee_dependents(employee_id=emp["id"], user="admin")
    assert len(deps) == 2

    # حذف فقط با مجوز
    pr.delete_employee_dependent(child["id"], user="admin")
    assert len(pr.list_employee_dependents(employee_id=emp["id"], user="admin")) == 1

    summary = pr.personnel_file_summary(emp["id"], user="admin")
    assert summary["employee"]["id"] == emp["id"]
    assert "contracts" in summary and "decrees" in summary
    assert "dependents" in summary and "history" in summary

    with pytest.raises(ValueError):
        pr.personnel_file_summary(99999, user="admin")


def test_personnel_permissions():
    emp = _employee(personnel_code="EMP-PERM")
    pr.save_employee_contract(
        {"employee_id": emp["id"], "contract_type": "permanent"}, user="admin"
    )
    pr.save_employee_dependent(
        {"employee_id": emp["id"], "full_name": "x", "relation": "child"},
        user="admin",
    )

    nobody = _actor_with()
    with pytest.raises(PermissionError):
        pr.list_employee_contracts(user=nobody)
    with pytest.raises(PermissionError):
        pr.save_employee_contract(
            {"employee_id": emp["id"], "contract_type": "permanent"}, user=nobody
        )

    viewer = _actor_with("payroll.view")
    assert len(pr.list_employee_contracts(user=viewer)) == 1
    assert len(pr.list_employee_dependents(user=viewer)) == 1
    with pytest.raises(PermissionError):
        pr.save_employee_dependent(
            {"employee_id": emp["id"], "full_name": "y", "relation": "child"},
            user=viewer,
        )

    manager = _actor_with("payroll.employees.manage")
    c = pr.save_employee_contract(
        {"employee_id": emp["id"], "contract_type": "temporary"}, user=manager
    )
    assert c["id"]
    h = pr.add_employee_history(
        {"employee_id": emp["id"], "event_type": "transfer", "title": "انتقال"},
        user=manager,
    )
    assert h["event_type_label"] == "انتقال"
