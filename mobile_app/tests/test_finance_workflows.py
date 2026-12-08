import importlib.util
import sys
from contextlib import closing
from pathlib import Path


DATABASE_MODULE = Path(__file__).resolve().parents[1] / "database.py"
MOBILE_APP_DIR = str(DATABASE_MODULE.parent)
if MOBILE_APP_DIR not in sys.path:
    sys.path.insert(0, MOBILE_APP_DIR)
SPEC = importlib.util.spec_from_file_location(
    "mobile_finance_under_test", DATABASE_MODULE
)
mobile_database = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mobile_database)


def test_deleting_customer_preserves_invoice_history(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(
        mobile_database, "get_database_path", lambda: database_path
    )
    mobile_database.initialize_database()

    customer_id = mobile_database.create_customer("مشتری آزمایشی")
    invoice_id = mobile_database.create_invoice(
        "INV-001", customer_id=customer_id, total=125000
    )

    mobile_database.delete_customer(customer_id)

    with closing(mobile_database.get_connection()) as connection:
        invoice = connection.execute(
            "SELECT customer_id, total FROM invoices WHERE id = ?",
            (invoice_id,),
        ).fetchone()
    assert invoice["customer_id"] is None
    assert invoice["total"] == 125000
