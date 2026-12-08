"""SQLite access, complete schema initialization, migrations, and mobile data helpers."""

import hashlib
import json
import math
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

DATABASE_NAME = "electrocalc.db"
CACHE_STAMP_KEY = "mobile_user_cache_updated_at"
DATABASE_SCHEMA_VERSION = 3

PROJECT_STATUSES = {
    "planned": "برنامه‌ریزی‌شده",
    "in_progress": "در حال انجام",
    "done": "پایان‌یافته",
    "cancelled": "لغوشده",
}

TASK_PRIORITIES = {
    "low": "کم",
    "medium": "متوسط",
    "high": "زیاد",
    "urgent": "فوری",
}

INVOICE_STATUSES = [
    "پیش‌نویس",
    "ارسال‌شده",
    "پرداخت‌شده",
    "لغوشده",
]

ACCESS_MAP = {
    "projects": "projects.view",
    "invoices": "invoices.view",
    "tasks": "tasks.view",
    "reports": "reports.view",
    "timesheets": "timesheets.view",
    "materials": "materials.view",
    "customers": "customers.view",
    "warehouse": "warehouse.view",
    "finance": "finance.view",
    "payroll": "payroll.view",
}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def get_database_path() -> Path:
    from kivy.app import App
    app = App.get_running_app()
    if app is None:
        return Path.cwd() / DATABASE_NAME
    return Path(app.user_data_dir) / DATABASE_NAME


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(str(get_database_path()), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection


def _migrate_schema(conn: sqlite3.Connection) -> None:
    """Apply additive schema changes without replacing existing user data."""
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if version > DATABASE_SCHEMA_VERSION:
        raise RuntimeError(
            "نسخه دیتابیس از نسخه پشتیبانی‌شده برنامه جدیدتر است."
        )

    additions = {
        "users": (
            ("full_name", "TEXT"),
            ("role", "TEXT NOT NULL DEFAULT 'engineer'"),
            ("phone", "TEXT"),
            ("active", "INTEGER NOT NULL DEFAULT 1"),
            ("avatar_path", "TEXT"),
            ("permissions", "TEXT"),
            ("job_title", "TEXT"),
            ("notes", "TEXT"),
            ("account_status", "TEXT NOT NULL DEFAULT 'active'"),
            ("last_login", "TEXT"),
            ("last_login_platform", "TEXT"),
            ("platform_windows", "INTEGER NOT NULL DEFAULT 1"),
            ("platform_android", "INTEGER NOT NULL DEFAULT 1"),
            ("is_superadmin", "INTEGER NOT NULL DEFAULT 0"),
            ("permissions_version", "INTEGER NOT NULL DEFAULT 1"),
            ("device_restriction", "INTEGER NOT NULL DEFAULT 0"),
            ("failed_login_count", "INTEGER NOT NULL DEFAULT 0"),
            ("locked_until", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
            ("updated_at", "TEXT"),
        ),
        "projects": (
            ("customer", "TEXT"),
            ("address", "TEXT"),
            ("description", "TEXT"),
            ("status", "TEXT NOT NULL DEFAULT 'in_progress'"),
            ("start_date", "TEXT"),
            ("end_date", "TEXT"),
            ("created_by", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
            ("updated_at", "TEXT"),
        ),
        "project_members": (
            ("project_id", "INTEGER NOT NULL DEFAULT 0"),
            ("username", "TEXT NOT NULL DEFAULT ''"),
            ("added_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "user_sessions": (
            ("token_hash", "TEXT NOT NULL DEFAULT ''"),
            ("username", "TEXT NOT NULL DEFAULT ''"),
            ("platform", "TEXT NOT NULL DEFAULT 'android'"),
            ("device_id", "TEXT"),
            ("device_name", "TEXT"),
            ("ip_address", "TEXT"),
            ("started_at", "TEXT NOT NULL DEFAULT ''"),
            ("last_seen", "TEXT NOT NULL DEFAULT ''"),
            ("expires_at", "TEXT NOT NULL DEFAULT ''"),
            ("revoked", "INTEGER NOT NULL DEFAULT 0"),
            ("revoked_at", "TEXT"),
            ("revoked_by", "TEXT"),
        ),
        "audit_log": (
            ("username", "TEXT"),
            ("action", "TEXT NOT NULL DEFAULT ''"),
            ("object_type", "TEXT"),
            ("object_id", "INTEGER"),
            ("description", "TEXT"),
            ("old_value", "TEXT"),
            ("new_value", "TEXT"),
            ("ip_address", "TEXT"),
            ("platform", "TEXT"),
            ("device_id", "TEXT"),
            ("status", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "reports": (
            ("project_id", "INTEGER NOT NULL DEFAULT 0"),
            ("author", "TEXT NOT NULL DEFAULT ''"),
            ("report_date", "TEXT NOT NULL DEFAULT ''"),
            ("title", "TEXT NOT NULL DEFAULT ''"),
            ("description", "TEXT"),
            ("hours", "REAL DEFAULT 0"),
            ("status", "TEXT NOT NULL DEFAULT 'pending'"),
            ("approved_by", "TEXT"),
            ("approved_at", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
            ("updated_at", "TEXT"),
        ),
        "timesheets": (
            ("username", "TEXT NOT NULL DEFAULT ''"),
            ("project_id", "INTEGER"),
            ("work_date", "TEXT NOT NULL DEFAULT ''"),
            ("start_time", "TEXT"),
            ("end_time", "TEXT"),
            ("hours", "REAL DEFAULT 0"),
            ("description", "TEXT"),
            ("status", "TEXT DEFAULT 'pending'"),
            ("approved_by", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
            ("updated_at", "TEXT"),
        ),
        "materials": (
            ("project_id", "INTEGER"),
            ("name", "TEXT NOT NULL DEFAULT ''"),
            ("quantity", "REAL DEFAULT 0"),
            ("unit", "TEXT"),
            ("unit_price", "REAL DEFAULT 0"),
            ("total_price", "REAL DEFAULT 0"),
            ("description", "TEXT"),
            ("created_by", "TEXT"),
            ("material_date", "TEXT"),
            ("status", "TEXT DEFAULT 'pending'"),
            ("approved_by", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "material_requests": (
            ("project_id", "INTEGER NOT NULL DEFAULT 0"),
            ("requester", "TEXT NOT NULL DEFAULT ''"),
            ("title", "TEXT NOT NULL DEFAULT ''"),
            ("description", "TEXT"),
            ("items_text", "TEXT"),
            ("total_estimate", "REAL DEFAULT 0"),
            ("status", "TEXT DEFAULT 'pending'"),
            ("customer_name", "TEXT"),
            ("admin_note", "TEXT"),
            ("approved_by", "TEXT"),
            ("approved_at", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "expenses": (
            ("project_id", "INTEGER"),
            ("title", "TEXT NOT NULL DEFAULT ''"),
            ("amount", "REAL DEFAULT 0"),
            ("category", "TEXT"),
            ("description", "TEXT"),
            ("created_by", "TEXT"),
            ("expense_date", "TEXT"),
            ("status", "TEXT DEFAULT 'pending'"),
            ("approved_by", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "files": (
            ("project_id", "INTEGER"),
            ("title", "TEXT NOT NULL DEFAULT ''"),
            ("filepath", "TEXT NOT NULL DEFAULT ''"),
            ("uploaded_by", "TEXT"),
            ("description", "TEXT"),
            ("uploaded_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "messages": (
            ("sender", "TEXT NOT NULL DEFAULT ''"),
            ("receiver", "TEXT NOT NULL DEFAULT ''"),
            ("subject", "TEXT"),
            ("body", "TEXT"),
            ("is_read", "INTEGER DEFAULT 0"),
            ("sent_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "warehouse": (
            ("code", "TEXT"),
            ("name", "TEXT NOT NULL DEFAULT ''"),
            ("category", "TEXT"),
            ("unit", "TEXT DEFAULT 'عدد'"),
            ("quantity", "REAL DEFAULT 0"),
            ("min_quantity", "REAL DEFAULT 0"),
            ("purchase_price", "REAL DEFAULT 0"),
            ("sale_price", "REAL DEFAULT 0"),
            ("supplier", "TEXT"),
            ("location", "TEXT"),
            ("description", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
            ("updated_at", "TEXT"),
        ),
        "warehouse_transactions": (
            ("warehouse_id", "INTEGER NOT NULL DEFAULT 0"),
            ("type", "TEXT NOT NULL DEFAULT ''"),
            ("quantity", "REAL NOT NULL DEFAULT 0"),
            ("unit_price", "REAL DEFAULT 0"),
            ("total_price", "REAL DEFAULT 0"),
            ("project_id", "INTEGER"),
            ("supplier", "TEXT"),
            ("note", "TEXT"),
            ("created_by", "TEXT"),
            ("trans_date", "TEXT NOT NULL DEFAULT ''"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "invoices": (
            ("number", "TEXT NOT NULL DEFAULT ''"),
            ("customer_id", "INTEGER"),
            ("project_id", "INTEGER"),
            ("issue_date", "TEXT NOT NULL DEFAULT ''"),
            ("due_date", "TEXT"),
            ("subtotal", "REAL DEFAULT 0"),
            ("discount", "REAL DEFAULT 0"),
            ("tax", "REAL DEFAULT 0"),
            ("total", "REAL DEFAULT 0"),
            ("paid", "REAL DEFAULT 0"),
            ("status", "TEXT DEFAULT 'پیش‌نویس'"),
            ("notes", "TEXT"),
            ("created_by", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "invoice_items": (
            ("invoice_id", "INTEGER NOT NULL DEFAULT 0"),
            ("description", "TEXT NOT NULL DEFAULT ''"),
            ("quantity", "REAL DEFAULT 1"),
            ("unit_price", "REAL DEFAULT 0"),
            ("total", "REAL DEFAULT 0"),
            ("item_type", "TEXT DEFAULT 'کالا'"),
        ),
        "customers": (
            ("name", "TEXT NOT NULL DEFAULT ''"),
            ("company", "TEXT"),
            ("phone", "TEXT"),
            ("mobile", "TEXT"),
            ("email", "TEXT"),
            ("address", "TEXT"),
            ("city", "TEXT"),
            ("national_id", "TEXT"),
            ("economic_code", "TEXT"),
            ("notes", "TEXT"),
            ("created_by", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "active_sessions": (
            ("username", "TEXT NOT NULL DEFAULT ''"),
            ("project_id", "INTEGER"),
            ("login_at", "TEXT NOT NULL DEFAULT ''"),
            ("last_ping", "TEXT NOT NULL DEFAULT ''"),
            ("is_active", "INTEGER DEFAULT 1"),
        ),
        "attendance_records": (
            ("leave_request_id", "INTEGER"),
        ),
        "app_settings": (
            ("value", "TEXT"),
            ("updated_at", "TEXT"),
        ),
        "notifications": (
            ("username", "TEXT NOT NULL DEFAULT ''"),
            ("title", "TEXT NOT NULL DEFAULT ''"),
            ("message", "TEXT"),
            ("category", "TEXT DEFAULT 'info'"),
            ("link_to", "TEXT"),
            ("is_read", "INTEGER DEFAULT 0"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "tasks": (
            ("project_id", "INTEGER NOT NULL DEFAULT 0"),
            ("title", "TEXT NOT NULL DEFAULT ''"),
            ("description", "TEXT"),
            ("assigned_to", "TEXT"),
            ("priority", "TEXT DEFAULT 'medium'"),
            ("status", "TEXT DEFAULT 'pending'"),
            ("due_date", "TEXT"),
            ("created_by", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
            ("completed_at", "TEXT"),
        ),
        "calendar_events": (
            ("title", "TEXT NOT NULL DEFAULT ''"),
            ("event_date", "TEXT NOT NULL DEFAULT ''"),
            ("category", "TEXT DEFAULT 'رویداد'"),
            ("color", "TEXT DEFAULT '#0284c7'"),
            ("created_by", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "employees": (
            ("user_id", "INTEGER"),
            ("username", "TEXT"),
            ("personnel_code", "TEXT NOT NULL DEFAULT ''"),
            ("national_id", "TEXT"),
            ("full_name", "TEXT NOT NULL DEFAULT ''"),
            ("job_title", "TEXT"),
            ("department", "TEXT"),
            ("phone", "TEXT"),
            ("base_salary", "REAL DEFAULT 0"),
            ("daily_rate", "REAL DEFAULT 0"),
            ("hourly_rate", "REAL DEFAULT 0"),
            ("employment_type", "TEXT DEFAULT 'full_time'"),
            ("bank_name", "TEXT"),
            ("bank_account", "TEXT"),
            ("iban", "TEXT"),
            ("insurance_no", "TEXT"),
            ("tax_country", "TEXT DEFAULT 'IR'"),
            ("tax_year", "INTEGER DEFAULT 1403"),
            ("hire_date", "TEXT"),
            ("custom_settings_json", "TEXT"),
            ("status", "TEXT DEFAULT 'active'"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
            ("updated_at", "TEXT"),
        ),
        "payroll_configs": (
            ("title", "TEXT NOT NULL DEFAULT ''"),
            ("country", "TEXT NOT NULL DEFAULT 'IR'"),
            ("year", "INTEGER NOT NULL DEFAULT 1403"),
            ("tax_exemption_monthly", "REAL DEFAULT 0"),
            ("tax_brackets_json", "TEXT"),
            ("employee_insurance_rate", "REAL DEFAULT 0"),
            ("employer_insurance_rate", "REAL DEFAULT 0"),
            ("overtime_rate", "REAL DEFAULT 1.4"),
            ("work_hours_monthly", "REAL DEFAULT 176"),
            ("housing_allowance_default", "REAL DEFAULT 0"),
            ("food_allowance_default", "REAL DEFAULT 0"),
            ("child_allowance_per_child", "REAL DEFAULT 0"),
            ("is_active", "INTEGER DEFAULT 1"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
            ("updated_at", "TEXT"),
        ),
        "payroll_runs": (
            ("period_name", "TEXT NOT NULL DEFAULT ''"),
            ("year", "INTEGER NOT NULL DEFAULT 1403"),
            ("month", "INTEGER NOT NULL DEFAULT 1"),
            ("start_date", "TEXT"),
            ("end_date", "TEXT"),
            ("project_id", "INTEGER"),
            ("total_gross", "REAL DEFAULT 0"),
            ("total_allowances", "REAL DEFAULT 0"),
            ("total_deductions", "REAL DEFAULT 0"),
            ("total_net", "REAL DEFAULT 0"),
            ("total_tax", "REAL DEFAULT 0"),
            ("total_insurance_employee", "REAL DEFAULT 0"),
            ("total_insurance_employer", "REAL DEFAULT 0"),
            ("status", "TEXT DEFAULT 'draft'"),
            ("is_locked", "INTEGER DEFAULT 0"),
            ("approved_by", "TEXT"),
            ("approved_at", "TEXT"),
            ("paid_at", "TEXT"),
            ("payment_ref", "TEXT"),
            ("notes", "TEXT"),
            ("created_by", "TEXT NOT NULL DEFAULT ''"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
            ("updated_at", "TEXT"),
        ),
        "payroll_slips": (
            ("payroll_run_id", "INTEGER NOT NULL DEFAULT 0"),
            ("employee_id", "INTEGER NOT NULL DEFAULT 0"),
            ("personnel_code", "TEXT NOT NULL DEFAULT ''"),
            ("full_name", "TEXT NOT NULL DEFAULT ''"),
            ("base_salary", "REAL DEFAULT 0"),
            ("worked_days", "REAL DEFAULT 30"),
            ("overtime_hours", "REAL DEFAULT 0"),
            ("overtime_amount", "REAL DEFAULT 0"),
            ("night_hours", "REAL DEFAULT 0"),
            ("night_amount", "REAL DEFAULT 0"),
            ("holiday_hours", "REAL DEFAULT 0"),
            ("holiday_amount", "REAL DEFAULT 0"),
            ("mission_hours", "REAL DEFAULT 0"),
            ("mission_amount", "REAL DEFAULT 0"),
            ("bonus_amount", "REAL DEFAULT 0"),
            ("commission_amount", "REAL DEFAULT 0"),
            ("housing_allowance", "REAL DEFAULT 0"),
            ("food_allowance", "REAL DEFAULT 0"),
            ("child_allowance", "REAL DEFAULT 0"),
            ("other_allowances", "REAL DEFAULT 0"),
            ("gross_salary", "REAL DEFAULT 0"),
            ("employee_insurance", "REAL DEFAULT 0"),
            ("employer_insurance", "REAL DEFAULT 0"),
            ("tax_amount", "REAL DEFAULT 0"),
            ("advance_deduction", "REAL DEFAULT 0"),
            ("loan_deduction", "REAL DEFAULT 0"),
            ("other_deductions", "REAL DEFAULT 0"),
            ("total_deductions", "REAL DEFAULT 0"),
            ("net_salary", "REAL DEFAULT 0"),
            ("items_detail_json", "TEXT"),
            ("status", "TEXT DEFAULT 'draft'"),
            ("payment_date", "TEXT"),
            ("payment_ref", "TEXT"),
            ("notes", "TEXT"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
            ("updated_at", "TEXT"),
        ),
        "company": (
            ("name", "TEXT"),
            ("logo_path", "TEXT"),
            ("address", "TEXT"),
            ("phone", "TEXT"),
            ("email", "TEXT"),
            ("website", "TEXT"),
            ("registration", "TEXT"),
            ("tax_id", "TEXT"),
            ("economic_code", "TEXT"),
            ("updated_at", "TEXT"),
        ),
        "user_permissions": (
            ("username", "TEXT NOT NULL DEFAULT ''"),
            ("permission_key", "TEXT NOT NULL DEFAULT ''"),
            ("allowed", "INTEGER NOT NULL DEFAULT 1"),
            ("granted_by", "TEXT"),
            ("granted_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "permissions": (
            ("label", "TEXT NOT NULL DEFAULT ''"),
            ("category", "TEXT NOT NULL DEFAULT ''"),
            ("help_text", "TEXT"),
            ("sort_order", "INTEGER NOT NULL DEFAULT 0"),
            ("active", "INTEGER NOT NULL DEFAULT 1"),
            ("is_system", "INTEGER NOT NULL DEFAULT 1"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ),
        "user_devices": (
            ("username", "TEXT NOT NULL DEFAULT ''"),
            ("platform", "TEXT NOT NULL DEFAULT ''"),
            ("device_id", "TEXT NOT NULL DEFAULT ''"),
            ("device_name", "TEXT"),
            ("status", "TEXT NOT NULL DEFAULT 'allowed'"),
            ("first_seen", "TEXT NOT NULL DEFAULT ''"),
            ("last_seen", "TEXT NOT NULL DEFAULT ''"),
            ("approved_by", "TEXT"),
        ),
        "sync_log": (
            ("username", "TEXT NOT NULL DEFAULT ''"),
            ("sync_date", "TEXT NOT NULL DEFAULT ''"),
            ("sync_type", "TEXT NOT NULL DEFAULT ''"),
            ("records_count", "INTEGER DEFAULT 0"),
            ("notes", "TEXT"),
        ),
    }

    conn.execute("BEGIN IMMEDIATE")
    try:
        existing_tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        for table, columns in additions.items():
            if table not in existing_tables:
                # A legacy database may predate a table entirely; the
                # CREATE TABLE IF NOT EXISTS block above owns creation.
                continue
            present = {
                row[1] for row in conn.execute(
                    "PRAGMA table_info({})".format(table)
                ).fetchall()
            }
            for name, definition in columns:
                if name not in present:
                    conn.execute(
                        "ALTER TABLE {} ADD COLUMN {} {}".format(
                            table, name, definition
                        )
                    )

        for table in ("projects", "reports", "timesheets"):
            if table not in existing_tables:
                continue
            conn.execute(
                "UPDATE {} SET updated_at = COALESCE(updated_at, created_at, '') "
                "WHERE updated_at IS NULL OR updated_at = ''".format(table)
            )

        index_specs = (
            ("idx_projects_status", "projects", "projects(status)"),
            ("idx_tasks_project_status", "tasks", "tasks(project_id, status)"),
            (
                "idx_timesheets_username_date",
                "timesheets",
                "timesheets(username, work_date)",
            ),
            (
                "idx_notifications_user_read",
                "notifications",
                "notifications(username, is_read)",
            ),
            (
                "idx_warehouse_transactions_item",
                "warehouse_transactions",
                "warehouse_transactions(warehouse_id, id)",
            ),
            (
                "idx_payroll_loans_emp",
                "payroll_loans",
                "payroll_loans(employee_id)",
            ),
            (
                "idx_payroll_loans_status",
                "payroll_loans",
                "payroll_loans(status)",
            ),
            (
                "idx_loan_installments_loan",
                "payroll_loan_installments",
                "payroll_loan_installments(loan_id)",
            ),
            (
                "idx_loan_installments_due",
                "payroll_loan_installments",
                "payroll_loan_installments(due_date, status)",
            ),
            (
                "idx_leave_requests_emp",
                "leave_requests",
                "leave_requests(employee_id)",
            ),
            (
                "idx_leave_requests_status",
                "leave_requests",
                "leave_requests(status)",
            ),
            (
                "idx_leave_requests_dates",
                "leave_requests",
                "leave_requests(start_date, end_date)",
            ),
            (
                "idx_leave_balances_emp",
                "leave_balances",
                "leave_balances(employee_id, year)",
            ),
            (
                "idx_workshops_status",
                "workshops",
                "workshops(status)",
            ),
            (
                "idx_contract_items_ws",
                "contract_items",
                "contract_items(workshop_id)",
            ),
            (
                "idx_emp_assign_emp",
                "employee_work_assignments",
                "employee_work_assignments(employee_id)",
            ),
            (
                "idx_emp_assign_ws",
                "employee_work_assignments",
                "employee_work_assignments(workshop_id)",
            ),
            (
                "idx_emp_contracts",
                "employee_contracts",
                "employee_contracts(employee_id)",
            ),
            (
                "idx_emp_decrees",
                "employee_decrees",
                "employee_decrees(employee_id)",
            ),
            (
                "idx_emp_dependents",
                "employee_dependents",
                "employee_dependents(employee_id)",
            ),
            (
                "idx_emp_history",
                "employee_history",
                "employee_history(employee_id)",
            ),
            (
                "idx_payroll_benefits_emp",
                "payroll_benefits",
                "payroll_benefits(employee_id, year)",
            ),
            (
                "idx_tax_exemptions_emp",
                "tax_exemptions",
                "tax_exemptions(employee_id)",
            ),
            (
                "idx_tax_documents_emp",
                "tax_documents",
                "tax_documents(employee_id, year)",
            ),
            (
                "idx_emp_settlements",
                "employee_settlements",
                "employee_settlements(employee_id)",
            ),
        )
        for index_name, table, target in index_specs:
            if table not in existing_tables:
                continue
            conn.execute(
                "CREATE INDEX IF NOT EXISTS {} ON {}".format(index_name, target)
            )

        if "payroll_runs" in existing_tables:
            duplicate = conn.execute(
                "SELECT 1 FROM payroll_runs GROUP BY year, month "
                "HAVING COUNT(*) > 1 LIMIT 1"
            ).fetchone()
            if not duplicate:
                conn.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS "
                    "idx_payroll_runs_unique_period ON payroll_runs(year, month)"
                )

        if "attendance_records" in existing_tables:
            duplicate = conn.execute(
                "SELECT 1 FROM attendance_records GROUP BY employee_id, work_date "
                "HAVING COUNT(*) > 1 LIMIT 1"
            ).fetchone()
            if not duplicate:
                conn.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS "
                    "idx_attendance_employee_date_unique "
                    "ON attendance_records(employee_id, work_date)"
                )

        conn.execute("PRAGMA user_version = {}".format(DATABASE_SCHEMA_VERSION))
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def initialize_database() -> Path:
    target = get_database_path()
    target.parent.mkdir(parents=True, exist_ok=True)

    if not target.exists():
        source = Path(__file__).resolve().parent / "assets" / DATABASE_NAME
        if source.is_file():
            shutil.copyfile(source, target)

    with closing(get_connection()) as conn:
        current_version = int(
            conn.execute("PRAGMA user_version").fetchone()[0]
        )
        if current_version > DATABASE_SCHEMA_VERSION:
            raise RuntimeError(
                "نسخه دیتابیس از نسخه پشتیبانی‌شده برنامه جدیدتر است."
            )

        # Create all tables if missing
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT,
                role TEXT NOT NULL DEFAULT 'engineer',
                phone TEXT,
                active INTEGER NOT NULL DEFAULT 1,
                avatar_path TEXT,
                permissions TEXT,
                job_title TEXT,
                notes TEXT,
                account_status TEXT NOT NULL DEFAULT 'active',
                last_login TEXT,
                last_login_platform TEXT,
                platform_windows INTEGER NOT NULL DEFAULT 1,
                platform_android INTEGER NOT NULL DEFAULT 1,
                is_superadmin INTEGER NOT NULL DEFAULT 0,
                permissions_version INTEGER NOT NULL DEFAULT 1,
                device_restriction INTEGER NOT NULL DEFAULT 0,
                failed_login_count INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                permission_key TEXT NOT NULL,
                allowed INTEGER NOT NULL DEFAULT 1,
                granted_by TEXT,
                granted_at TEXT NOT NULL,
                UNIQUE(username, permission_key)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token_hash TEXT UNIQUE NOT NULL,
                username TEXT NOT NULL,
                platform TEXT NOT NULL DEFAULT 'android',
                device_id TEXT,
                device_name TEXT,
                ip_address TEXT,
                started_at TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0,
                revoked_at TEXT,
                revoked_by TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT,
                action TEXT NOT NULL,
                object_type TEXT,
                object_id INTEGER,
                description TEXT,
                old_value TEXT,
                new_value TEXT,
                ip_address TEXT,
                platform TEXT,
                device_id TEXT,
                status TEXT,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                customer TEXT,
                address TEXT,
                description TEXT,
                status TEXT NOT NULL DEFAULT 'in_progress',
                start_date TEXT,
                end_date TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS project_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                username TEXT NOT NULL,
                added_at TEXT NOT NULL,
                UNIQUE(project_id, username)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                author TEXT NOT NULL,
                report_date TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                hours REAL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                approved_by TEXT,
                approved_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS timesheets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                project_id INTEGER,
                work_date TEXT NOT NULL,
                start_time TEXT,
                end_time TEXT,
                hours REAL DEFAULT 0,
                description TEXT,
                status TEXT DEFAULT 'pending',
                approved_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS materials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER,
                name TEXT NOT NULL,
                quantity REAL DEFAULT 0,
                unit TEXT,
                unit_price REAL DEFAULT 0,
                total_price REAL DEFAULT 0,
                description TEXT,
                created_by TEXT,
                material_date TEXT,
                status TEXT DEFAULT 'pending',
                approved_by TEXT,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS material_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                requester TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                items_text TEXT,
                total_estimate REAL DEFAULT 0,
                status TEXT DEFAULT 'pending',
                customer_name TEXT,
                admin_note TEXT,
                approved_by TEXT,
                approved_at TEXT,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER,
                title TEXT NOT NULL,
                amount REAL DEFAULT 0,
                category TEXT,
                description TEXT,
                created_by TEXT,
                expense_date TEXT,
                status TEXT DEFAULT 'pending',
                approved_by TEXT,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER,
                title TEXT NOT NULL,
                filepath TEXT NOT NULL,
                uploaded_by TEXT,
                description TEXT,
                uploaded_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender TEXT NOT NULL,
                receiver TEXT NOT NULL,
                subject TEXT,
                body TEXT,
                is_read INTEGER DEFAULT 0,
                sent_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS warehouse (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE,
                name TEXT NOT NULL,
                category TEXT,
                unit TEXT DEFAULT 'عدد',
                quantity REAL DEFAULT 0,
                min_quantity REAL DEFAULT 0,
                purchase_price REAL DEFAULT 0,
                sale_price REAL DEFAULT 0,
                supplier TEXT,
                location TEXT,
                description TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS warehouse_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                warehouse_id INTEGER NOT NULL,
                type TEXT NOT NULL,
                quantity REAL NOT NULL,
                unit_price REAL DEFAULT 0,
                total_price REAL DEFAULT 0,
                project_id INTEGER,
                supplier TEXT,
                note TEXT,
                created_by TEXT,
                trans_date TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                number TEXT UNIQUE NOT NULL,
                customer_id INTEGER,
                project_id INTEGER,
                issue_date TEXT NOT NULL,
                due_date TEXT,
                subtotal REAL DEFAULT 0,
                discount REAL DEFAULT 0,
                tax REAL DEFAULT 0,
                total REAL DEFAULT 0,
                paid REAL DEFAULT 0,
                status TEXT DEFAULT 'پیش‌نویس',
                notes TEXT,
                created_by TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS invoice_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_id INTEGER NOT NULL,
                description TEXT NOT NULL,
                quantity REAL DEFAULT 1,
                unit_price REAL DEFAULT 0,
                total REAL DEFAULT 0,
                item_type TEXT DEFAULT 'کالا',
                FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                company TEXT,
                phone TEXT,
                mobile TEXT,
                email TEXT,
                address TEXT,
                city TEXT,
                national_id TEXT,
                economic_code TEXT,
                notes TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS active_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                project_id INTEGER,
                login_at TEXT NOT NULL,
                last_ping TEXT NOT NULL,
                is_active INTEGER DEFAULT 1
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT,
                category TEXT DEFAULT 'info',
                link_to TEXT,
                is_read INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                assigned_to TEXT,
                priority TEXT DEFAULT 'medium',
                status TEXT DEFAULT 'pending',
                due_date TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                completed_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS calendar_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                event_date TEXT NOT NULL,
                category TEXT DEFAULT 'رویداد',
                color TEXT DEFAULT '#0284c7',
                created_by TEXT,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS company (
                id INTEGER PRIMARY KEY,
                name TEXT,
                logo_path TEXT,
                address TEXT,
                phone TEXT,
                email TEXT,
                website TEXT,
                registration TEXT,
                tax_id TEXT,
                economic_code TEXT,
                updated_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS permissions (
                key TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                category TEXT NOT NULL,
                help_text TEXT,
                sort_order INTEGER NOT NULL DEFAULT 0,
                active INTEGER NOT NULL DEFAULT 1,
                is_system INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                platform TEXT NOT NULL,
                device_id TEXT NOT NULL,
                device_name TEXT,
                status TEXT NOT NULL DEFAULT 'allowed',
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                approved_by TEXT,
                UNIQUE(username, platform, device_id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS sync_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                sync_date TEXT NOT NULL,
                sync_type TEXT NOT NULL,
                records_count INTEGER DEFAULT 0,
                notes TEXT
            )
        """)

        # Payroll tables (kept in sync with the desktop schema).
        conn.execute("""
            CREATE TABLE IF NOT EXISTS employees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                username TEXT,
                personnel_code TEXT UNIQUE NOT NULL,
                national_id TEXT,
                full_name TEXT NOT NULL,
                job_title TEXT,
                department TEXT,
                phone TEXT,
                base_salary REAL DEFAULT 0,
                daily_rate REAL DEFAULT 0,
                hourly_rate REAL DEFAULT 0,
                employment_type TEXT DEFAULT 'full_time',
                bank_name TEXT,
                bank_account TEXT,
                iban TEXT,
                insurance_no TEXT,
                tax_country TEXT DEFAULT 'IR',
                tax_year INTEGER DEFAULT 1403,
                hire_date TEXT,
                custom_settings_json TEXT,
                status TEXT DEFAULT 'active',
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS employee_salary_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                effective_date TEXT NOT NULL,
                base_salary REAL DEFAULT 0,
                daily_rate REAL DEFAULT 0,
                hourly_rate REAL DEFAULT 0,
                change_reason TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS payroll_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rule_code TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'earning',
                rule_type TEXT NOT NULL DEFAULT 'formula',
                fixed_amount REAL DEFAULT 0,
                percentage_rate REAL DEFAULT 0,
                base_variable TEXT DEFAULT 'base_salary',
                formula_expression TEXT,
                brackets_json TEXT,
                exemption_amount REAL DEFAULT 0,
                is_enabled INTEGER DEFAULT 1,
                is_taxable INTEGER DEFAULT 0,
                is_insurable INTEGER DEFAULT 0,
                target_type TEXT DEFAULT 'all',
                target_value TEXT,
                start_date TEXT,
                end_date TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS payroll_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                rules_json TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS attendance_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                work_date TEXT NOT NULL,
                entry_time TEXT,
                exit_time TEXT,
                worked_hours REAL DEFAULT 0,
                delay_minutes REAL DEFAULT 0,
                early_leave_minutes REAL DEFAULT 0,
                absence_hours REAL DEFAULT 0,
                leave_hours REAL DEFAULT 0,
                leave_type TEXT DEFAULT 'paid',
                overtime_hours REAL DEFAULT 0,
                night_hours REAL DEFAULT 0,
                holiday_hours REAL DEFAULT 0,
                mission_hours REAL DEFAULT 0,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE,
                UNIQUE(employee_id, work_date)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS shifts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                standard_hours REAL DEFAULT 8.0,
                is_night_shift INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS payroll_configs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                country TEXT NOT NULL DEFAULT 'IR',
                year INTEGER NOT NULL DEFAULT 1403,
                tax_exemption_monthly REAL DEFAULT 0,
                tax_brackets_json TEXT,
                employee_insurance_rate REAL DEFAULT 0,
                employer_insurance_rate REAL DEFAULT 0,
                overtime_rate REAL DEFAULT 1.4,
                work_hours_monthly REAL DEFAULT 176,
                housing_allowance_default REAL DEFAULT 0,
                food_allowance_default REAL DEFAULT 0,
                child_allowance_per_child REAL DEFAULT 0,
                is_active INTEGER DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                UNIQUE(country, year)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS payroll_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                period_name TEXT NOT NULL,
                year INTEGER NOT NULL,
                month INTEGER NOT NULL,
                start_date TEXT,
                end_date TEXT,
                project_id INTEGER,
                total_gross REAL DEFAULT 0,
                total_allowances REAL DEFAULT 0,
                total_deductions REAL DEFAULT 0,
                total_net REAL DEFAULT 0,
                total_tax REAL DEFAULT 0,
                total_insurance_employee REAL DEFAULT 0,
                total_insurance_employer REAL DEFAULT 0,
                status TEXT DEFAULT 'draft',
                is_locked INTEGER DEFAULT 0,
                approved_by TEXT,
                approved_at TEXT,
                paid_at TEXT,
                payment_ref TEXT,
                notes TEXT,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS payroll_slips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                payroll_run_id INTEGER NOT NULL,
                employee_id INTEGER NOT NULL,
                personnel_code TEXT NOT NULL,
                full_name TEXT NOT NULL,
                base_salary REAL DEFAULT 0,
                worked_days REAL DEFAULT 30,
                overtime_hours REAL DEFAULT 0,
                overtime_amount REAL DEFAULT 0,
                night_hours REAL DEFAULT 0,
                night_amount REAL DEFAULT 0,
                holiday_hours REAL DEFAULT 0,
                holiday_amount REAL DEFAULT 0,
                mission_hours REAL DEFAULT 0,
                mission_amount REAL DEFAULT 0,
                bonus_amount REAL DEFAULT 0,
                commission_amount REAL DEFAULT 0,
                housing_allowance REAL DEFAULT 0,
                food_allowance REAL DEFAULT 0,
                child_allowance REAL DEFAULT 0,
                other_allowances REAL DEFAULT 0,
                gross_salary REAL DEFAULT 0,
                employee_insurance REAL DEFAULT 0,
                employer_insurance REAL DEFAULT 0,
                tax_amount REAL DEFAULT 0,
                advance_deduction REAL DEFAULT 0,
                loan_deduction REAL DEFAULT 0,
                other_deductions REAL DEFAULT 0,
                total_deductions REAL DEFAULT 0,
                net_salary REAL DEFAULT 0,
                items_detail_json TEXT,
                status TEXT DEFAULT 'draft',
                payment_date TEXT,
                payment_ref TEXT,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (payroll_run_id) REFERENCES payroll_runs(id) ON DELETE CASCADE,
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS payroll_loans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                loan_type TEXT NOT NULL DEFAULT 'loan',
                title TEXT NOT NULL,
                principal REAL NOT NULL DEFAULT 0,
                installment_count INTEGER NOT NULL DEFAULT 1,
                installment_amount REAL NOT NULL DEFAULT 0,
                first_due_date TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                notes TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS payroll_loan_installments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                loan_id INTEGER NOT NULL,
                installment_no INTEGER NOT NULL,
                due_date TEXT,
                amount REAL NOT NULL DEFAULT 0,
                paid_amount REAL NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                paid_at TEXT,
                payroll_run_id INTEGER,
                payroll_slip_id INTEGER,
                payment_ref TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (loan_id) REFERENCES payroll_loans(id) ON DELETE CASCADE,
                UNIQUE(loan_id, installment_no)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS leave_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                leave_type TEXT NOT NULL,
                title TEXT,
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                hours REAL DEFAULT 0,
                days REAL DEFAULT 0,
                is_hourly INTEGER DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                reason TEXT,
                approved_by TEXT,
                approved_at TEXT,
                rejection_reason TEXT,
                applied_to_attendance INTEGER DEFAULT 0,
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS leave_balances (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                leave_type TEXT NOT NULL,
                year INTEGER NOT NULL,
                entitled_days REAL DEFAULT 0,
                used_days REAL DEFAULT 0,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                UNIQUE(employee_id, leave_type, year),
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS workshops (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT,
                title TEXT NOT NULL,
                location TEXT,
                manager_name TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS contract_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                workshop_id INTEGER,
                contract_no TEXT,
                title TEXT NOT NULL,
                description TEXT,
                unit TEXT,
                quantity REAL DEFAULT 0,
                unit_price REAL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'active',
                start_date TEXT,
                end_date TEXT,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (workshop_id) REFERENCES workshops(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS employee_work_assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                workshop_id INTEGER,
                contract_item_id INTEGER,
                start_date TEXT NOT NULL,
                end_date TEXT,
                allocation_percent REAL DEFAULT 100,
                notes TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (employee_id) REFERENCES employees(id),
                FOREIGN KEY (workshop_id) REFERENCES workshops(id),
                FOREIGN KEY (contract_item_id) REFERENCES contract_items(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS employee_contracts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                contract_no TEXT,
                contract_type TEXT NOT NULL DEFAULT 'permanent',
                start_date TEXT,
                end_date TEXT,
                work_location TEXT,
                job_title TEXT,
                notes TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS employee_decrees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                decree_no TEXT,
                decree_type TEXT NOT NULL DEFAULT 'other',
                title TEXT NOT NULL,
                description TEXT,
                issue_date TEXT,
                effective_date TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS employee_dependents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                full_name TEXT NOT NULL,
                relation TEXT,
                national_id TEXT,
                birth_date TEXT,
                is_insured INTEGER NOT NULL DEFAULT 0,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS employee_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                event_type TEXT NOT NULL DEFAULT 'other',
                event_date TEXT,
                title TEXT NOT NULL,
                from_value TEXT,
                to_value TEXT,
                description TEXT,
                decree_id INTEGER,
                created_by TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (employee_id) REFERENCES employees(id),
                FOREIGN KEY (decree_id) REFERENCES employee_decrees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS payroll_benefits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                year INTEGER NOT NULL,
                kind TEXT NOT NULL,
                amount REAL NOT NULL DEFAULT 0,
                base_amount REAL DEFAULT 0,
                factor REAL DEFAULT 0,
                notes TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                UNIQUE(employee_id, year, kind),
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS tax_exemptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                exemption_type TEXT NOT NULL DEFAULT 'other',
                title TEXT,
                amount REAL NOT NULL DEFAULT 0,
                period_start TEXT,
                period_end TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                notes TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS tax_documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                year INTEGER NOT NULL,
                kind TEXT NOT NULL DEFAULT 'withholding',
                total_income REAL DEFAULT 0,
                total_tax REAL DEFAULT 0,
                total_insurance REAL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'draft',
                issued_date TEXT,
                notes TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                UNIQUE(employee_id, year, kind),
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS employee_settlements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                settlement_date TEXT NOT NULL,
                total_amount REAL NOT NULL DEFAULT 0,
                breakdown_json TEXT,
                status TEXT NOT NULL DEFAULT 'draft',
                notes TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        _migrate_schema(conn)

        conn.commit()
    return target


def _permitted(permissions, permission):
    if permissions is None:
        return True
    if permission in permissions:
        return True
    section = permission.split(".", 1)[0]
    return f"{section}.manage" in permissions


def dashboard_counts(permissions=None) -> dict[str, int]:
    with closing(get_connection()) as connection:
        counts = {}
        for table, permission in ACCESS_MAP.items():
            if not _permitted(permissions, permission):
                continue
            exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                (table,),
            ).fetchone()
            counts[table] = (
                int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                if exists
                else 0
            )
        # Pending approvals count
        try:
            r_pending = connection.execute("SELECT COUNT(*) FROM reports WHERE status = 'pending'").fetchone()[0]
            t_pending = connection.execute("SELECT COUNT(*) FROM timesheets WHERE status = 'pending'").fetchone()[0]
            m_pending = connection.execute("SELECT COUNT(*) FROM material_requests WHERE status = 'pending'").fetchone()[0]
            e_pending = connection.execute("SELECT COUNT(*) FROM expenses WHERE status = 'pending'").fetchone()[0]
            counts["pending_approvals"] = r_pending + t_pending + m_pending + e_pending
        except Exception:
            counts["pending_approvals"] = 0

        # Low stock count
        try:
            counts["low_stock"] = connection.execute("SELECT COUNT(*) FROM warehouse WHERE quantity <= min_quantity").fetchone()[0]
        except Exception:
            counts["low_stock"] = 0

        return counts


# --- Data Access Helpers ---

def list_projects(search="", limit=200):
    term = f"%{str(search or '').strip()}%"
    with closing(get_connection()) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM projects WHERE name LIKE ? OR customer LIKE ? ORDER BY id DESC LIMIT ?",
            (term, term, limit)
        ).fetchall()]


def create_project(name, customer="", description="", status="in_progress", created_by=""):
    with closing(get_connection()) as conn:
        cur = conn.execute(
            "INSERT INTO projects (name, customer, description, status, created_by, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, customer, description, status, created_by, _now(), _now())
        )
        conn.commit()
        return cur.lastrowid


def update_project(project_id, name, customer="", description="", status="in_progress"):
    with closing(get_connection()) as conn:
        conn.execute(
            "UPDATE projects SET name = ?, customer = ?, description = ?, status = ?, updated_at = ? WHERE id = ?",
            (name, customer, description, status, _now(), project_id)
        )
        conn.commit()


def delete_project(project_id):
    with closing(get_connection()) as conn:
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.commit()


def list_users(search="", limit=200):
    term = f"%{str(search or '').strip()}%"
    with closing(get_connection()) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, username, full_name, role, phone, active, account_status, job_title, created_at, platform_windows, platform_android, is_superadmin FROM users "
            "WHERE username LIKE ? OR full_name LIKE ? ORDER BY id DESC LIMIT ?",
            (term, term, limit)
        ).fetchall()]


def list_user_permissions(username):
    import permissions as permission_module

    with closing(get_connection()) as conn:
        user = conn.execute(
            "SELECT username, permissions FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if not user:
            return []
        return sorted(
            permission_module._expand(
                permission_module.explicit_permissions(conn, user)
            )
        )


def set_user_permissions(username, permission_keys, granted_by):
    import permissions as permission_module

    selected = {
        permission_module.LEGACY_ALIASES.get(raw, raw)
        for raw in (str(key).strip() for key in permission_keys)
        if raw
    }
    known = set(permission_module.GENERAL_PERMISSIONS)
    for section_keys in permission_module.SECTION_PERMISSIONS.values():
        known.update(section_keys)
    known.update(
        {
            "exports.data",
            "approvals.view",
            "approvals.manage",
            "audit.view",
            "audit.manage",
            "settings.view",
            "settings.manage",
            "company.view",
            "company.edit",
            "backup.view",
            "backup.create",
            "backup.restore",
            "backup.delete",
            "database.health",
            "database.manage",
        }
    )
    unknown = selected - known
    if unknown:
        raise ValueError("مجوز ناشناخته: {}".format(", ".join(sorted(unknown))))

    with closing(get_connection()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            actor = conn.execute(
                "SELECT * FROM users WHERE username = ?", (granted_by,)
            ).fetchone()
            target = conn.execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()
            if not actor:
                raise PermissionError("کاربر اعطا‌کننده مجوز یافت نشد.")
            if not target:
                raise ValueError("کاربر هدف یافت نشد.")
            if not permission_module.has_permission(
                conn, actor, "users.permissions"
            ):
                raise PermissionError("مجوز مدیریت دسترسی کاربران را ندارید.")
            if permission_module.is_superadmin(target):
                raise PermissionError("مجوزهای مدیر اصلی قابل تغییر نیست.")

            actor_permissions = permission_module.effective_permissions(
                conn, actor
            )
            if (
                not permission_module.is_superadmin(actor)
                and not selected.issubset(actor_permissions)
            ):
                raise PermissionError(
                    "نمی‌توانید مجوزی را که خودتان ندارید اعطا کنید."
                )

            old_permissions = permission_module.explicit_permissions(
                conn, target
            )
            conn.execute(
                "DELETE FROM user_permissions WHERE username = ?", (username,)
            )
            now = _now()
            conn.executemany(
                "INSERT INTO user_permissions "
                "(username, permission_key, allowed, granted_by, granted_at) "
                "VALUES (?, ?, 1, ?, ?)",
                [
                    (username, key, granted_by, now)
                    for key in sorted(selected)
                ],
            )
            conn.execute(
                "UPDATE users SET permissions = ?, "
                "permissions_version = permissions_version + 1, updated_at = ? "
                "WHERE username = ?",
                (",".join(sorted(selected)), now, username),
            )
            conn.execute(
                "INSERT INTO audit_log "
                "(username, action, object_type, object_id, description, "
                "old_value, new_value, platform, status, created_at) "
                "VALUES (?, 'permissions_update', 'user', ?, ?, ?, ?, "
                "'android', 'success', ?)",
                (
                    granted_by,
                    target["id"],
                    "به‌روزرسانی مجوزهای کاربر {}".format(username),
                    ",".join(sorted(old_permissions)),
                    ",".join(sorted(selected)),
                    now,
                ),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def list_reports(project_id=None, limit=100):
    with closing(get_connection()) as conn:
        if project_id:
            return [dict(r) for r in conn.execute("SELECT * FROM reports WHERE project_id = ? ORDER BY id DESC LIMIT ?", (project_id, limit)).fetchall()]
        return [dict(r) for r in conn.execute("SELECT * FROM reports ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]


def create_report(project_id, author, title, description="", hours=0.0, report_date=None):
    report_date = report_date or _now().split("T")[0]
    timestamp = _now()
    with closing(get_connection()) as conn:
        cur = conn.execute(
            "INSERT INTO reports (project_id, author, report_date, title, description, hours, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
            (project_id, author, report_date, title, description, hours, timestamp, timestamp)
        )
        conn.commit()
        return cur.lastrowid


def update_report_status(report_id, status, approved_by):
    with closing(get_connection()) as conn:
        cursor = conn.execute(
            "UPDATE reports SET status = ?, approved_by = ?, approved_at = ?, "
            "updated_at = ? WHERE id = ? AND status = 'pending'",
            (status, approved_by, _now(), _now(), report_id),
        )
        if cursor.rowcount != 1:
            raise ValueError("گزارش در انتظار وجود ندارد یا قبلاً بررسی شده است.")
        conn.commit()


def list_tasks(project_id=None, limit=100):
    with closing(get_connection()) as conn:
        if project_id:
            return [dict(r) for r in conn.execute("SELECT * FROM tasks WHERE project_id = ? ORDER BY id DESC LIMIT ?", (project_id, limit)).fetchall()]
        return [dict(r) for r in conn.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]


def create_task(project_id, title, description="", assigned_to="", priority="medium", due_date="", created_by=""):
    with closing(get_connection()) as conn:
        cur = conn.execute(
            "INSERT INTO tasks (project_id, title, description, assigned_to, priority, status, due_date, created_by, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
            (project_id, title, description, assigned_to, priority, due_date, created_by, _now())
        )
        conn.commit()
        return cur.lastrowid


def update_task_status(task_id, status):
    completed_at = _now() if status == "completed" else None
    with closing(get_connection()) as conn:
        conn.execute("UPDATE tasks SET status = ?, completed_at = ? WHERE id = ?", (status, completed_at, task_id))
        conn.commit()


def list_invoices(limit=100):
    with closing(get_connection()) as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM invoices ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]


def list_customers(limit=200):
    with closing(get_connection()) as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM customers ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]


def create_customer(name, company="", phone="", mobile="", email="", address="", notes="", created_by=""):
    with closing(get_connection()) as conn:
        cur = conn.execute(
            "INSERT INTO customers (name, company, phone, mobile, email, address, notes, created_by, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (name, company, phone, mobile, email, address, notes, created_by, _now())
        )
        conn.commit()
        return cur.lastrowid


def list_warehouse_items(search="", limit=200):
    term = f"%{str(search or '').strip()}%"
    with closing(get_connection()) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM warehouse WHERE name LIKE ? OR code LIKE ? ORDER BY id DESC LIMIT ?",
            (term, term, limit)
        ).fetchall()]


def create_warehouse_item(code, name, category="", unit="عدد", quantity=0.0, min_quantity=0.0, purchase_price=0.0, sale_price=0.0, location=""):
    name = str(name or "").strip()
    code = str(code or "").strip() or None
    numeric_values = (quantity, min_quantity, purchase_price, sale_price)
    if not name:
        raise ValueError("نام کالا الزامی است.")
    if any(
        not math.isfinite(float(value)) or float(value) < 0
        for value in numeric_values
    ):
        raise ValueError("مقادیر انبار و قیمت‌ها نمی‌توانند منفی باشند.")

    with closing(get_connection()) as conn:
        cur = conn.execute(
            "INSERT INTO warehouse (code, name, category, unit, quantity, min_quantity, purchase_price, sale_price, location, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (code, name, category, unit, quantity, min_quantity, purchase_price, sale_price, location, _now(), _now())
        )
        conn.commit()
        return cur.lastrowid


def record_stock_transaction(item_id, trans_type, qty, unit_price=0.0, project_id=None, note="", created_by=""):
    if trans_type not in {"in", "out"}:
        raise ValueError("نوع تراکنش انبار نامعتبر است.")
    if (
        not math.isfinite(float(qty))
        or not math.isfinite(float(unit_price))
        or float(qty) <= 0
        or float(unit_price) < 0
    ):
        raise ValueError("تعداد باید مثبت و قیمت نمی‌تواند منفی باشد.")

    with closing(get_connection()) as conn:
        item = conn.execute("SELECT quantity FROM warehouse WHERE id = ?", (item_id,)).fetchone()
        if not item:
            raise ValueError("کالا پیدا نشد.")
        current_qty = item["quantity"]
        new_qty = current_qty + qty if trans_type == "in" else current_qty - qty
        if new_qty < 0:
            raise ValueError("موجودی نمی‌تواند منفی شود.")

        conn.execute("UPDATE warehouse SET quantity = ?, updated_at = ? WHERE id = ?", (new_qty, _now(), item_id))
        conn.execute(
            "INSERT INTO warehouse_transactions (warehouse_id, type, quantity, unit_price, total_price, project_id, note, created_by, trans_date, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (item_id, trans_type, qty, unit_price, qty * unit_price, project_id, note, created_by, _now().split("T")[0], _now())
        )
        conn.commit()


SYNC_TABLES = ("projects", "reports", "timesheets")


def merge_sync_delta(payload):
    """Merge allowlisted, newer Windows sync rows without touching other data."""
    if not isinstance(payload, dict) or not isinstance(payload.get("tables"), dict):
        raise ValueError("ساختار داده همگام‌سازی معتبر نیست.")

    merged = 0
    with closing(get_connection()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            for table in SYNC_TABLES:
                rows = payload["tables"].get(table, [])
                if not isinstance(rows, list):
                    raise ValueError("داده جدول {} معتبر نیست.".format(table))
                info = conn.execute(
                    "PRAGMA table_info({})".format(table)
                ).fetchall()
                columns = {row["name"] for row in info}
                primary_key = next(
                    (row["name"] for row in info if row["pk"]), None
                )
                timestamp_column = (
                    "updated_at" if "updated_at" in columns else "created_at"
                )
                for row in rows:
                    if not isinstance(row, dict):
                        raise ValueError("رکورد همگام‌سازی باید شیء باشد.")
                    if any(key not in columns for key in row):
                        raise ValueError(
                            "رکورد همگام‌سازی شامل ستون پشتیبانی‌نشده است."
                        )
                    safe_row = {
                        key: value for key, value in row.items()
                        if key in columns
                    }
                    if (
                        not primary_key
                        or primary_key not in safe_row
                        or timestamp_column not in safe_row
                        or "created_at" not in safe_row
                    ):
                        raise ValueError(
                            "شناسه یا زمان رکورد همگام‌سازی وجود ندارد."
                        )
                    created_at = safe_row["created_at"]
                    if not isinstance(created_at, str) or not created_at.strip():
                        raise ValueError(
                            "زمان ایجاد رکورد همگام‌سازی معتبر نیست."
                        )
                    incoming_time = safe_row[timestamp_column]
                    if (
                        not isinstance(incoming_time, str)
                        or not incoming_time.strip()
                    ):
                        raise ValueError("زمان رکورد همگام‌سازی معتبر نیست.")
                    existing = conn.execute(
                        "SELECT {}, created_at FROM {} WHERE {} = ?".format(
                            timestamp_column, table, primary_key
                        ),
                        (safe_row[primary_key],),
                    ).fetchone()
                    if (
                        existing is not None
                        and str(existing["created_at"] or "") != created_at
                    ):
                        raise ValueError(
                            "تعارض شناسه در جدول {}؛ رکورد موجود حفظ شد.".format(
                                table
                            )
                        )
                    existing_time = (
                        str(existing[0] or "") if existing is not None else ""
                    )
                    if existing is not None and incoming_time <= existing_time:
                        continue

                    names = list(safe_row)
                    assignments = [
                        "{} = excluded.{}".format(name, name)
                        for name in names if name != primary_key
                    ]
                    if not assignments:
                        continue
                    statement = (
                        "INSERT INTO {} ({}) VALUES ({}) "
                        "ON CONFLICT({}) DO UPDATE SET {}".format(
                            table,
                            ", ".join(names),
                            ", ".join("?" for _ in names),
                            primary_key,
                            ", ".join(assignments),
                        )
                    )
                    conn.execute(
                        statement, [safe_row[name] for name in names]
                    )
                    merged += 1
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return merged


def merge_projects(rows):
    if not isinstance(rows, list):
        return 0
    return merge_sync_delta({"tables": {"projects": rows}})


# ========================================================
# Additional CRUD Operations (Full Feature Parity)
# ========================================================

def create_user(username, password, full_name="", role="engineer", phone="", job_title="", platform_win=1, platform_and=1, is_superadmin=0):
    import bcrypt
    import permissions as permission_module

    username = str(username or "").strip()
    role = str(role or "engineer").strip()
    if len(username) < 3 or any(character.isspace() for character in username):
        raise ValueError("نام کاربری باید حداقل ۳ نویسه و بدون فاصله باشد.")
    if len(password or "") < 8:
        raise ValueError("رمز عبور باید حداقل ۸ نویسه باشد.")
    if role not in {"admin", "engineer", "viewer"}:
        raise ValueError("نقش کاربر معتبر نیست.")
    if role == "admin" and not is_superadmin:
        raise PermissionError("برای ساخت مدیر، مدیر اصلی باید مجوزها را تعیین کند.")

    pwd_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")
    with closing(get_connection()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            now = _now()
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, full_name, role, phone, job_title, active, account_status, platform_windows, platform_android, is_superadmin, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 1, 'active', ?, ?, ?, ?, ?)",
                (
                    username,
                    pwd_hash,
                    full_name,
                    role,
                    phone,
                    job_title,
                    int(platform_win),
                    int(platform_and),
                    int(is_superadmin),
                    now,
                    now,
                ),
            )
            if not is_superadmin:
                grants = permission_module.LEGACY_ROLE_DEFAULTS.get(role, ())
                conn.executemany(
                    "INSERT INTO user_permissions "
                    "(username, permission_key, allowed, granted_by, granted_at) "
                    "VALUES (?, ?, 1, 'role_default', ?)",
                    [(username, key, now) for key in grants],
                )
                conn.execute(
                    "UPDATE users SET permissions = ? WHERE username = ?",
                    (",".join(grants), username),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return cur.lastrowid


def update_user(user_id, full_name="", role="engineer", phone="", job_title="", active=1, account_status="active", platform_win=1, platform_and=1):
    with closing(get_connection()) as conn:
        conn.execute(
            "UPDATE users SET full_name = ?, role = ?, phone = ?, job_title = ?, active = ?, account_status = ?, platform_windows = ?, platform_android = ?, updated_at = ? WHERE id = ?",
            (full_name, role, phone, job_title, int(active), account_status, int(platform_win), int(platform_and), _now(), user_id)
        )
        conn.commit()


def reset_user_password(user_id, new_password):
    import bcrypt
    pwd_hash = bcrypt.hashpw(new_password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")
    with closing(get_connection()) as conn:
        conn.execute("UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?", (pwd_hash, _now(), user_id))
        conn.commit()


def delete_user(user_id):
    with closing(get_connection()) as conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()


def list_project_members(project_id):
    with closing(get_connection()) as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM project_members WHERE project_id = ?", (project_id,)).fetchall()]


def add_project_member(project_id, username):
    with closing(get_connection()) as conn:
        conn.execute("INSERT OR IGNORE INTO project_members (project_id, username, added_at) VALUES (?, ?, ?)", (project_id, username, _now()))
        conn.commit()


def remove_project_member(project_id, username):
    with closing(get_connection()) as conn:
        conn.execute("DELETE FROM project_members WHERE project_id = ? AND username = ?", (project_id, username))
        conn.commit()


def update_customer(customer_id, name, company="", phone="", mobile="", email="", address="", notes=""):
    with closing(get_connection()) as conn:
        conn.execute(
            "UPDATE customers SET name = ?, company = ?, phone = ?, mobile = ?, email = ?, address = ?, notes = ? WHERE id = ?",
            (name, company, phone, mobile, email, address, notes, customer_id)
        )
        conn.commit()


def delete_customer(customer_id):
    with closing(get_connection()) as conn:
        conn.execute(
            "UPDATE invoices SET customer_id = NULL WHERE customer_id = ?",
            (customer_id,),
        )
        conn.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
        conn.commit()


def create_invoice(number, customer_id=None, project_id=None, issue_date=None, due_date="", subtotal=0.0, discount=0.0, tax=0.0, total=0.0, status="پیش‌نویس", notes="", created_by=""):
    issue_date = issue_date or _now().split("T")[0]
    with closing(get_connection()) as conn:
        cur = conn.execute(
            "INSERT INTO invoices (number, customer_id, project_id, issue_date, due_date, subtotal, discount, tax, total, status, notes, created_by, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (number, customer_id, project_id, issue_date, due_date, subtotal, discount, tax, total, status, notes, created_by, _now())
        )
        conn.commit()
        return cur.lastrowid


def update_invoice(invoice_id, customer_id=None, project_id=None, issue_date=None, due_date="", subtotal=0.0, discount=0.0, tax=0.0, total=0.0, status="پیش‌نویس", notes=""):
    with closing(get_connection()) as conn:
        conn.execute(
            "UPDATE invoices SET customer_id = ?, project_id = ?, issue_date = ?, due_date = ?, subtotal = ?, discount = ?, tax = ?, total = ?, status = ?, notes = ? WHERE id = ?",
            (customer_id, project_id, issue_date, due_date, subtotal, discount, tax, total, status, notes, invoice_id)
        )
        conn.commit()


def delete_invoice(invoice_id):
    with closing(get_connection()) as conn:
        conn.execute("DELETE FROM invoices WHERE id = ?", (invoice_id,))
        conn.commit()


def list_invoice_items(invoice_id):
    with closing(get_connection()) as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM invoice_items WHERE invoice_id = ?", (invoice_id,)).fetchall()]


def add_invoice_item(invoice_id, description, quantity=1.0, unit_price=0.0, item_type="کالا"):
    total = quantity * unit_price
    with closing(get_connection()) as conn:
        conn.execute(
            "INSERT INTO invoice_items (invoice_id, description, quantity, unit_price, total, item_type) VALUES (?, ?, ?, ?, ?, ?)",
            (invoice_id, description, quantity, unit_price, total, item_type)
        )
        # Recalculate subtotal and total of invoice
        sub = conn.execute("SELECT COALESCE(SUM(total), 0) FROM invoice_items WHERE invoice_id = ?", (invoice_id,)).fetchone()[0]
        inv = conn.execute("SELECT discount, tax FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
        disc = inv["discount"] if inv else 0
        tx = inv["tax"] if inv else 0
        tot = sub - disc + tx
        conn.execute("UPDATE invoices SET subtotal = ?, total = ? WHERE id = ?", (sub, tot, invoice_id))
        conn.commit()


def delete_invoice_item(item_id):
    with closing(get_connection()) as conn:
        inv_item = conn.execute("SELECT invoice_id FROM invoice_items WHERE id = ?", (item_id,)).fetchone()
        if inv_item:
            invoice_id = inv_item["invoice_id"]
            conn.execute("DELETE FROM invoice_items WHERE id = ?", (item_id,))
            sub = conn.execute("SELECT COALESCE(SUM(total), 0) FROM invoice_items WHERE invoice_id = ?", (invoice_id,)).fetchone()[0]
            inv = conn.execute("SELECT discount, tax FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
            disc = inv["discount"] if inv else 0
            tx = inv["tax"] if inv else 0
            tot = sub - disc + tx
            conn.execute("UPDATE invoices SET subtotal = ?, total = ? WHERE id = ?", (sub, tot, invoice_id))
        conn.commit()


def update_warehouse_item(item_id, code, name, category="", unit="عدد", quantity=0.0, min_quantity=0.0, purchase_price=0.0, sale_price=0.0, location=""):
    name = str(name or "").strip()
    code = str(code or "").strip() or None
    if not name:
        raise ValueError("نام کالا الزامی است.")
    if any(
        not math.isfinite(float(value)) or float(value) < 0
        for value in (quantity, min_quantity, purchase_price, sale_price)
    ):
        raise ValueError("مقادیر انبار و قیمت‌ها نمی‌توانند منفی باشند.")

    with closing(get_connection()) as conn:
        conn.execute(
            "UPDATE warehouse SET code = ?, name = ?, category = ?, unit = ?, quantity = ?, min_quantity = ?, purchase_price = ?, sale_price = ?, location = ?, updated_at = ? WHERE id = ?",
            (code, name, category, unit, quantity, min_quantity, purchase_price, sale_price, location, _now(), item_id)
        )
        conn.commit()


def delete_warehouse_item(item_id):
    with closing(get_connection()) as conn:
        transactions = conn.execute(
            "SELECT COUNT(*) FROM warehouse_transactions WHERE warehouse_id = ?",
            (item_id,),
        ).fetchone()[0]
        if transactions:
            raise ValueError(
                "کالای دارای گردش انبار حذف نمی‌شود؛ سابقه تراکنش باید حفظ شود."
            )
        conn.execute("DELETE FROM warehouse WHERE id = ?", (item_id,))
        conn.commit()


def list_warehouse_transactions(warehouse_id=None, limit=100):
    with closing(get_connection()) as conn:
        if warehouse_id:
            return [dict(r) for r in conn.execute("SELECT * FROM warehouse_transactions WHERE warehouse_id = ? ORDER BY id DESC LIMIT ?", (warehouse_id, limit)).fetchall()]
        return [dict(r) for r in conn.execute("SELECT * FROM warehouse_transactions ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]


def create_timesheet(username, work_date=None, hours=0.0, description="", project_id=1, status="pending"):
    work_date = work_date or _now().split("T")[0]
    timestamp = _now()
    with closing(get_connection()) as conn:
        cur = conn.execute(
            "INSERT INTO timesheets (username, project_id, work_date, hours, description, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (username, project_id, work_date, hours, description, status, timestamp, timestamp)
        )
        conn.commit()
        return cur.lastrowid


def create_material_request(requester, title, description="", project_id=1, total_estimate=0.0):
    with closing(get_connection()) as conn:
        cur = conn.execute(
            "INSERT INTO material_requests (project_id, requester, title, description, total_estimate, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'pending', ?)",
            (project_id, requester, title, description, total_estimate, _now())
        )
        conn.commit()
        return cur.lastrowid


def create_expense(title, amount=0.0, category="عمومی", description="", created_by="", project_id=1):
    with closing(get_connection()) as conn:
        cur = conn.execute(
            "INSERT INTO expenses (project_id, title, amount, category, description, created_by, expense_date, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)",
            (project_id, title, amount, category, description, created_by, _now().split("T")[0], _now())
        )
        conn.commit()
        return cur.lastrowid
