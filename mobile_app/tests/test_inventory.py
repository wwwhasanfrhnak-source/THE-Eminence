import importlib.util
import sqlite3
import sys
from pathlib import Path

import pytest


DATABASE_MODULE = Path(__file__).resolve().parents[1] / "database.py"
MOBILE_APP_DIR = str(DATABASE_MODULE.parent)
if MOBILE_APP_DIR not in sys.path:
    sys.path.insert(0, MOBILE_APP_DIR)
SPEC = importlib.util.spec_from_file_location(
    "mobile_inventory_under_test", DATABASE_MODULE
)
mobile_database = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mobile_database)


def _initialize(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(
        mobile_database, "get_database_path", lambda: database_path
    )
    mobile_database.initialize_database()


def test_inventory_movements_are_atomic_and_preserve_transaction_history(
    tmp_path, monkeypatch
):
    _initialize(tmp_path, monkeypatch)
    item_id = mobile_database.create_warehouse_item(
        "WIRE-1", "سیم برق", quantity=5, min_quantity=2
    )

    mobile_database.record_stock_transaction(item_id, "in", 3, 10)
    with pytest.raises(ValueError):
        mobile_database.record_stock_transaction(item_id, "out", 9, 10)

    item = mobile_database.list_warehouse_items()[0]
    transactions = mobile_database.list_warehouse_transactions(item_id)
    assert item["quantity"] == 8
    assert len(transactions) == 1
    assert transactions[0]["type"] == "in"

    with pytest.raises(ValueError):
        mobile_database.delete_warehouse_item(item_id)


def test_inventory_rejects_non_finite_quantities(tmp_path, monkeypatch):
    _initialize(tmp_path, monkeypatch)

    with pytest.raises(ValueError):
        mobile_database.create_warehouse_item(
            "WIRE-2", "کابل", quantity=float("nan")
        )

    with sqlite3.connect(str(mobile_database.get_database_path())) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM warehouse"
        ).fetchone()[0]
    assert count == 0
