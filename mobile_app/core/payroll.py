"""Mobile core wrapper for Payroll calculations and data access.

The authoritative payroll engine lives in :mod:`electrocalc.core.payroll` so
desktop and Android always produce identical numbers, permissions, and audit
records.  This module only re-exports that engine for the Kivy app and binds
the engine to the Android SQLite database/exports directory.

The binding is resolved lazily on every call because this module is imported
before the Kivy ``App`` exists.  At import time ``database.get_database_path``
falls back to the current working directory; once the app is running the real
path is the app's writable ``user_data_dir``.  Binding only once at import
would therefore make Payroll read and write a different (read-only or empty)
database on Android.
"""

from pathlib import Path

import electrocalc.core.payroll as _engine

_MOBILE_DB = None


def _bind_mobile_runtime(force=False):
    """Point the shared engine at the active mobile database."""
    global _MOBILE_DB
    try:
        from database import get_database_path

        db_path = Path(get_database_path()).resolve()
    except Exception:
        return _MOBILE_DB

    if not force and _MOBILE_DB == db_path:
        return _MOBILE_DB

    try:
        import electrocalc.data.database as database_module
        import electrocalc.utils.paths as paths_module
    except Exception:
        return _MOBILE_DB

    database_module.DB_FILE = db_path
    # Keep every desktop path helper (exports, uploads, logs) inside the
    # writable mobile data directory instead of the read-only app bundle.
    paths_module._DATA_DIR = db_path.parent
    paths_module.data_dir = lambda: db_path.parent
    paths_module.db_path = lambda: db_path
    _MOBILE_DB = db_path
    return _MOBILE_DB


def _mobile_exports_dir():
    if _MOBILE_DB is None:
        _bind_mobile_runtime()
    if _MOBILE_DB is None:
        return _engine.exports_dir()
    target = Path(_MOBILE_DB).parent / "exports"
    target.mkdir(parents=True, exist_ok=True)
    return target


# Resolve at call time so the function always follows the active database.
_engine.exports_dir = _mobile_exports_dir

_mobile_font = Path(__file__).resolve().parents[1] / "assets" / "Vazirmatn-Regular.ttf"
if _mobile_font.is_file():
    _engine._get_persian_pdf_font = lambda: str(_mobile_font)

_bind_mobile_runtime()

DEFAULT_TAX_BRACKETS_IR1403 = _engine.DEFAULT_TAX_BRACKETS_IR1403

__all__ = [
    "DEFAULT_TAX_BRACKETS_IR1403",
    "get_payroll_config",
    "save_payroll_config",
    "create_employee",
    "update_employee",
    "get_employee",
    "list_employees",
    "delete_employee",
    "calculate_tax",
    "calculate_payroll_slip_values",
    "create_payroll_run",
    "save_slip_in_run",
    "approve_payroll_run",
    "mark_payroll_run_paid",
    "get_payroll_run",
    "list_payroll_runs",
    "list_slips_for_run",
    "get_slip",
    "delete_payroll_run",
    "export_payslip_pdf",
    "export_payroll_excel",
    "payroll_summary",
    "list_payment_records",
    "get_employee_slip_history",
    "record_employee_salary_change",
    "get_employee_salary_history",
    "list_payroll_rules",
    "get_payroll_rule",
    "save_payroll_rule",
    "delete_payroll_rule",
    "list_payroll_templates",
    "get_payroll_template",
    "save_payroll_template",
    "delete_payroll_template",
    "copy_payroll_template",
    "apply_payroll_template",
    "list_attendance_records",
    "get_attendance_record",
    "save_attendance_record",
    "delete_attendance_record",
    "list_shifts",
    "save_shift",
    "delete_shift",
    "create_loan",
    "list_loans",
    "get_loan",
    "update_loan",
    "cancel_loan",
    "delete_loan",
    "settle_loan",
    "record_loan_payment",
    "get_due_loan_installments",
    "get_employee_loan_balance",
    "loan_summary",
]


def _forward(name):
    """Wrap an engine callable so it rebinds to the active mobile DB first."""

    def call(*args, **kwargs):
        _bind_mobile_runtime()
        return getattr(_engine, name)(*args, **kwargs)

    call.__name__ = name
    call.__doc__ = getattr(_engine, name).__doc__
    call.__wrapped__ = getattr(_engine, name)
    return call


get_payroll_config = _forward("get_payroll_config")
save_payroll_config = _forward("save_payroll_config")
create_employee = _forward("create_employee")
update_employee = _forward("update_employee")
get_employee = _forward("get_employee")
list_employees = _forward("list_employees")
delete_employee = _forward("delete_employee")
calculate_tax = _forward("calculate_tax")
calculate_payroll_slip_values = _forward("calculate_payroll_slip_values")
create_payroll_run = _forward("create_payroll_run")
save_slip_in_run = _forward("save_slip_in_run")
approve_payroll_run = _forward("approve_payroll_run")
mark_payroll_run_paid = _forward("mark_payroll_run_paid")
get_payroll_run = _forward("get_payroll_run")
list_payroll_runs = _forward("list_payroll_runs")
list_slips_for_run = _forward("list_slips_for_run")
get_slip = _forward("get_slip")
delete_payroll_run = _forward("delete_payroll_run")
export_payslip_pdf = _forward("export_payslip_pdf")
export_payroll_excel = _forward("export_payroll_excel")
payroll_summary = _forward("payroll_summary")
list_payment_records = _forward("list_payment_records")
get_employee_slip_history = _forward("get_employee_slip_history")
record_employee_salary_change = _forward("record_employee_salary_change")
get_employee_salary_history = _forward("get_employee_salary_history")
list_payroll_rules = _forward("list_payroll_rules")
get_payroll_rule = _forward("get_payroll_rule")
save_payroll_rule = _forward("save_payroll_rule")
delete_payroll_rule = _forward("delete_payroll_rule")
list_payroll_templates = _forward("list_payroll_templates")
get_payroll_template = _forward("get_payroll_template")
save_payroll_template = _forward("save_payroll_template")
delete_payroll_template = _forward("delete_payroll_template")
copy_payroll_template = _forward("copy_payroll_template")
apply_payroll_template = _forward("apply_payroll_template")
list_attendance_records = _forward("list_attendance_records")
get_attendance_record = _forward("get_attendance_record")
save_attendance_record = _forward("save_attendance_record")
delete_attendance_record = _forward("delete_attendance_record")
list_shifts = _forward("list_shifts")
save_shift = _forward("save_shift")
delete_shift = _forward("delete_shift")
create_loan = _forward("create_loan")
list_loans = _forward("list_loans")
get_loan = _forward("get_loan")
update_loan = _forward("update_loan")
cancel_loan = _forward("cancel_loan")
delete_loan = _forward("delete_loan")
settle_loan = _forward("settle_loan")
record_loan_payment = _forward("record_loan_payment")
get_due_loan_installments = _forward("get_due_loan_installments")
get_employee_loan_balance = _forward("get_employee_loan_balance")
loan_summary = _forward("loan_summary")
