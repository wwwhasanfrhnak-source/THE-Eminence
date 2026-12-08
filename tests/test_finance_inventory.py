"""End-to-end service tests for invoices, finance KPIs, and inventory."""

import uuid
from datetime import date, timedelta

import pytest

from electrocalc.auth import security, sessions, users
from electrocalc.core import (
    customers,
    finance,
    invoices,
    management,
    projects,
    warehouse,
)
from electrocalc.data.database import get_connection


@pytest.fixture
def authenticated_admin():
    username = "finance_admin_" + uuid.uuid4().hex[:10]
    device_id = "test-device-" + uuid.uuid4().hex[:8]
    connection = get_connection()
    try:
        connection.execute(
            """
            INSERT INTO users
                (username, password_hash, full_name, role, active,
                 account_status, platform_windows, platform_android,
                 is_superadmin, permissions_version, created_at, updated_at)
            VALUES (?, ?, 'Finance test admin', 'admin', 1, 'active',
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
        device_name="Finance test",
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


def _today():
    return date.today().isoformat()


def _tomorrow():
    return (date.today() + timedelta(days=1)).isoformat()


def test_invoice_totals_and_project_finance(authenticated_admin):
    suffix = uuid.uuid4().hex[:8]
    actor_name = authenticated_admin["username"]

    customer_id = customers.create_customer(
        f"مشتری تست {suffix}", company="شرکت تست", mobile="09120000000"
    )
    project_id = projects.create_project(
        f"پروژه مالی {suffix}", customer=f"مشتری تست {suffix}"
    )

    items = [
        {"description": "کابل", "quantity": 2, "unit_price": 100_000},
        {"description": "اجرت", "quantity": 1, "unit_price": 50_000},
    ]
    invoice_id, number = invoices.create_invoice(
        customer_id=customer_id,
        project_id=project_id,
        issue_date=_today(),
        due_date=_tomorrow(),
        items=items,
        discount=10,
        tax=5,
        created_by=actor_name,
        status="ارسال‌شده",
    )

    invoice, saved_items = invoices.get_invoice(invoice_id)
    assert number.startswith("INV-")
    assert invoice["subtotal"] == pytest.approx(250_000)
    assert invoice["discount"] == pytest.approx(10)
    assert invoice["tax"] == pytest.approx(5)
    assert invoice["total"] == pytest.approx(236_250)
    assert invoice["status"] == "ارسال‌شده"
    assert [item["total"] for item in saved_items] == pytest.approx(
        [200_000, 50_000]
    )

    expense_id = management.create_expense(
        project_id=project_id,
        title=f"هزینه پروژه {suffix}",
        amount=36_250,
        category="سایر",
        created_by=actor_name,
        expense_date=_today(),
    )
    management.approve_item("expenses", expense_id, actor_name)

    item_id = warehouse.create_item(
        f"کابل پروژه {suffix}", quantity=5, min_quantity=1,
        purchase_price=10_000,
    )
    warehouse.add_transaction(
        item_id=item_id,
        trans_type="out",
        quantity=2,
        unit_price=10_000,
        project_id=project_id,
        created_by=actor_name,
    )

    rows = finance.get_projects_finance(
        start_date=date.today(), end_date=date.today()
    )
    project_row = next(row for row in rows if row["id"] == project_id)
    assert project_row["income"] == pytest.approx(236_250)
    assert project_row["expense"] == pytest.approx(56_250)
    assert project_row["profit"] == pytest.approx(180_000)
    assert project_row["margin"] == pytest.approx(180_000 / 236_250 * 100)

    kpi = finance.get_kpi(start_date=date.today(), end_date=date.today())
    assert kpi["income"] >= 236_250
    assert kpi["expense"] >= 56_250
    assert kpi["profit"] == pytest.approx(kpi["income"] - kpi["expense"])


def test_inventory_rejects_negative_stock_and_preserves_history(
    authenticated_admin,
):
    item_id = warehouse.create_item(
        f"سیم تست {uuid.uuid4().hex[:8]}",
        quantity=5,
        min_quantity=2,
        purchase_price=1_000,
    )

    out_id = warehouse.add_transaction(item_id, "out", 2, 1_500)
    item = warehouse.get_item(item_id)
    assert item["quantity"] == 3

    with pytest.raises(ValueError, match="موجودی"):
        warehouse.add_transaction(item_id, "out", 4, 1_500)
    assert warehouse.get_item(item_id)["quantity"] == 3
    assert len(warehouse.list_transactions(item_id=item_id)) == 1

    with pytest.raises(ValueError, match="سابقه"):
        warehouse.delete_item(item_id)

    assert warehouse.delete_transaction(out_id) is True
    assert warehouse.get_item(item_id)["quantity"] == 5
    assert warehouse.delete_transaction(out_id) is False

    in_id = warehouse.add_transaction(item_id, "in", 10, 900)
    warehouse.add_transaction(item_id, "out", 12, 1_500)
    assert warehouse.get_item(item_id)["quantity"] == 3
    with pytest.raises(ValueError, match="موجودی"):
        warehouse.delete_transaction(in_id)
    assert warehouse.get_item(item_id)["quantity"] == 3

    with pytest.raises(ValueError):
        warehouse.add_transaction(item_id, "out", -1, 1_000)
    with pytest.raises(ValueError):
        warehouse.add_transaction(item_id, "out", 1, -1)


def test_warehouse_low_stock_and_validation(authenticated_admin):
    low_id = warehouse.create_item(
        f"کالای کم {uuid.uuid4().hex[:8]}",
        quantity=1,
        min_quantity=2,
        purchase_price=2_500,
    )
    healthy_id = warehouse.create_item(
        f"کالای سالم {uuid.uuid4().hex[:8]}",
        quantity=5,
        min_quantity=2,
        purchase_price=1_000,
    )

    low_ids = {row["id"] for row in warehouse.list_items(low_stock_only=True)}
    assert low_id in low_ids
    assert healthy_id not in low_ids

    stats = warehouse.get_stats()
    assert stats["total_items"] >= 2
    assert stats["low_stock"] >= 1
    assert stats["total_value"] >= 7_500

    with pytest.raises(ValueError):
        warehouse.update_item(low_id, "   ")
    with pytest.raises(ValueError):
        warehouse.add_transaction(10**12, "out", 1, 1_000)
