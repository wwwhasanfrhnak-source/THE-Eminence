"""تست یکپارچگی حقوق و دستمزد با گزارش مالی پروژه‌ها."""

import uuid

import pytest

from electrocalc.auth import security, sessions, users
from electrocalc.core import finance as fin
from electrocalc.core import payroll as pr
from electrocalc.data.database import get_connection, init_db


@pytest.fixture
def authenticated_admin():
    username = "finpay_admin_" + uuid.uuid4().hex[:10]
    device_id = "test-device-" + uuid.uuid4().hex[:8]
    connection = get_connection()
    try:
        connection.execute(
            """
            INSERT INTO users
                (username, password_hash, full_name, role, active,
                 account_status, platform_windows, platform_android,
                 is_superadmin, permissions_version, created_at, updated_at)
            VALUES (?, ?, 'Finance payroll admin', 'admin', 1, 'active',
                    1, 1, 1, 1, '2026-01-01', '2026-01-01')
            """,
            (username, users.hash_password("test-admin-password")),
        )
        connection.commit()
    finally:
        connection.close()

    login = sessions.start_login(
        username,
        "test-admin-password",
        platform="windows",
        device_id=device_id,
        device_name="Finance payroll test",
    )
    actor = dict(login["user"])
    actor.update(
        session_token=login["token"],
        session_id=login["session_id"],
        platform="windows",
        device_id=device_id,
    )
    security.set_actor(actor)
    try:
        yield actor
    finally:
        security.clear_actor()


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_finance_payroll.db"
    monkeypatch.setattr("electrocalc.data.database.DB_FILE", db_file)
    monkeypatch.setattr("electrocalc.utils.paths.db_path", lambda: db_file)
    init_db()
    yield db_file


def _seed_project_and_run(actor):
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO projects (name, status, created_at) VALUES ('پروژه تست', 'active', '2024-01-01')"
        )
        conn.commit()
        pid = conn.execute("SELECT id FROM projects ORDER BY id DESC LIMIT 1").fetchone()["id"]
    finally:
        conn.close()

    pr.save_payroll_config(
        {
            "country": "IR", "year": 1403, "title": "t",
            "tax_exemption_monthly": 1, "tax_brackets": [],
            "employee_insurance_rate": 0.07, "employer_insurance_rate": 0.23,
            "overtime_rate": 1.4, "work_hours_monthly": 176,
            "housing_allowance_default": 0, "food_allowance_default": 0,
            "child_allowance_per_child": 0,
        },
        user=actor,
    )
    emp = pr.create_employee(
        {"personnel_code": "EMP-FN", "full_name": "کارمند مالی", "base_salary": 20_000_000},
        user=actor,
    )
    run = pr.create_payroll_run(
        "فروردین", 1403, 1, project_id=pid, created_by="admin", user=actor,
    )
    pr.save_slip_in_run(run["id"], emp["id"], {"worked_days": 30}, user=actor)
    pr.approve_payroll_run(run["id"], approved_by="admin", user=actor)
    return pid, run, emp


def test_payroll_cost_in_project_finance(authenticated_admin):
    pid, run, emp = _seed_project_and_run(authenticated_admin)

    projects = fin.get_projects_finance("all")
    target = next(p for p in projects if p["id"] == pid)
    assert target["payroll_cost"] > 0
    # هزینه پروژه باید شامل حقوق باشد
    assert target["expense"] >= target["payroll_cost"]

    kpi = fin.get_kpi("all")
    assert kpi["expense"] > 0


def test_payroll_cost_excludes_draft_runs(authenticated_admin):
    pid, run, emp = _seed_project_and_run(authenticated_admin)
    # یک دوره draft دیگر با همان پروژه ایجاد می‌کنیم
    draft = pr.create_payroll_run(
        "اردیبهشت", 1403, 2, project_id=pid, created_by="admin",
        user=authenticated_admin,
    )
    pr.save_slip_in_run(draft["id"], emp["id"], {"worked_days": 30}, user=authenticated_admin)

    projects = fin.get_projects_finance("all")
    target = next(p for p in projects if p["id"] == pid)
    conn = get_connection()
    try:
        approved_total = conn.execute(
            "SELECT COALESCE(SUM(s.gross_salary),0) AS t FROM payroll_slips s "
            "JOIN payroll_runs r ON r.id=s.payroll_run_id "
            "WHERE r.project_id=? AND r.status IN ('approved','paid')", (pid,)
        ).fetchone()["t"]
    finally:
        conn.close()
    assert target["payroll_cost"] == pytest.approx(approved_total)
