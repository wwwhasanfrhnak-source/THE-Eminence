"""Regression tests for the mobile Payroll database binding.

The mobile app imports :mod:`core.payroll` before Kivy creates the ``App``.
At that moment ``database.get_database_path()`` points at the working
directory.  The wrapper must rebind on each call so Payroll never reads or
writes a different database once the real ``user_data_dir`` is known.
"""

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MOBILE_APP = ROOT / "mobile_app"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(MOBILE_APP) not in sys.path:
    sys.path.insert(0, str(MOBILE_APP))

import database  # noqa: E402
import core.payroll as payroll  # noqa: E402

CONFIG = {
    "country": "IR",
    "year": 1403,
    "title": "binding-test",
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


def _title(database_path):
    with sqlite3.connect(database_path) as connection:
        row = connection.execute(
            "SELECT title FROM payroll_configs ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return row[0] if row else None


def test_payroll_rebinds_to_the_active_mobile_database(tmp_path, monkeypatch):
    first = tmp_path / "first" / "electrocalc.db"
    second = tmp_path / "second" / "electrocalc.db"

    for database_path, title in ((first, "first"), (second, "second")):
        monkeypatch.setattr(
            database, "get_database_path", lambda path=database_path: path
        )
        database.initialize_database()

        config = dict(CONFIG)
        config["title"] = title
        payroll.save_payroll_config(config)

        assert database_path.is_file()
        assert _title(database_path) == title
        assert payroll._MOBILE_DB == database_path.resolve()

    # The second call must not leak into the first database.
    assert _title(first) == "first"
    assert _title(second) == "second"

    monkeypatch.setattr(
        database, "get_database_path", lambda: second
    )
    exports = payroll._engine.exports_dir()
    assert exports == second.parent / "exports"
    assert exports.is_dir()
