"""اتصال به پایگاه داده SQLite — سازگار با EXE + sync."""

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime

from electrocalc.utils.logger import log
from electrocalc.utils.paths import db_path


# ========================================================
# تشخیص مسیر دیتابیس
# ========================================================
DB_FILE = db_path()
DATABASE_SCHEMA_VERSION = 3

# ========================================================
# Connection Pooling (thread-local)
# ========================================================
# هر نخ (thread) یک اتصال پایدار نگه می‌دارد تا باز و بسته شدن مکرر
# (overhead Handbook) حذف شود. در پایان برنامه close_all_connections() صدا زده می‌شود.
_local = threading.local()
_connections_lock = threading.Lock()
_all_connections: set[sqlite3.Connection] = set()


class _PooledConnection(sqlite3.Connection):
    """اتصال SQLite با close() امن برای pooling.

    کدهای موجود در سراسر پروژه در finallyها conn.close() را صدا می‌زنند.
    در حالت pooling این متد نباید اتصال مشترک را واقعاً ببندد؛ بستن واقعی
    فقط از طریق close_all_connections() (در shutdown برنامه) انجام می‌شود.
    """

    def close(self):  # noqa: D102 -Compat with sqlite3.Connection API
        return None

    def _hard_close(self) -> None:
        super().close()


def _is_pooled(conn) -> bool:
    return isinstance(conn, _PooledConnection)


def _close_conn(conn) -> None:
    """بستن واقعی اتصال؛ برای اتصال‌های pooling از مسیر داخلی استفاده می‌کند."""
    try:
        with _connections_lock:
            _all_connections.discard(conn)
        if _is_pooled(conn):
            conn._hard_close()
        else:
            conn.close()
    except Exception:
        pass


def _configure_pragmas(conn: sqlite3.Connection) -> None:
    """تنظیمات بهینه SQLite برای WAL و عملکرد بالا."""
    cur = conn.cursor()
    cur.execute("PRAGMA journal_mode = WAL")
    cur.execute("PRAGMA synchronous = NORMAL")
    cur.execute("PRAGMA busy_timeout = 5000")
    cur.execute("PRAGMA foreign_keys = ON")
    # kept cache bigger for read-heavy workloads (dashboard, reports)
    cur.execute("PRAGMA cache_size = -64000")  # ~64 MB
    cur.execute("PRAGMA mmap_size = 268435456")  # 256 MB memory-mapped I/O
    cur.execute("PRAGMA wal_autocheckpoint = 1000")
    cur.close()


def get_connection() -> sqlite3.Connection:
    """اتصال SQLite را برمی‌گرداند (cache شده در هر thread).

    در första فراخوانی برای هر thread یک اتصال جدید ساخته و تنظیم می‌شود;
    در فراخوان‌های بعدی همان اتصال بازشده بازگردانده می‌شود.
    """
    existing = getattr(_local, "conn", None)
    cached_file = getattr(_local, "db_file", None)
    if existing is not None and cached_file != str(DB_FILE):
        # مسیر دیتابیس تغییر کرده (مثلاً در تست‌ها)؛ اتصال قدیمی را رها می‌کنیم.
        _close_conn(existing)
        _local.conn = None
        existing = None
    if existing is not None:
        try:
            existing.execute("SELECT 1")
            return existing
        except (sqlite3.ProgrammingError, sqlite3.OperationalError):
            # اتصال بسته شده یا نامعتبر است؛ جدید می‌سازیم
            _close_conn(existing)
            _local.conn = None

    conn = sqlite3.connect(str(DB_FILE), factory=_PooledConnection)
    conn.row_factory = sqlite3.Row
    _configure_pragmas(conn)

    _local.conn = conn
    _local.db_file = str(DB_FILE)
    with _connections_lock:
        _all_connections.add(conn)

    log.debug("اتصال جدید SQLite ساخته شد (thread=%s)", threading.current_thread().name)
    return conn


def close_all_connections() -> None:
    """تمام اتصالات کش شده را می‌بندد (در shutdown برنامه صدا شود)."""
    with _connections_lock:
        conns = list(_all_connections)
        _all_connections.clear()
    for conn in conns:
        _close_conn(conn)
    _local.conn = None
    _local.db_file = None
    log.info("تمام اتصالات SQLite (%d عدد) ببندد.", len(conns))


@contextmanager
def connection():
    """اتصال خودکار-بسته‌شونده برای جلوگیری از نشتی اتصال.

   注意: چون get_connection() الان اتصال کش‌شده برمی‌گرداند، این contextmanager
    اتصال را **بست نمی‌دهد** ( فقط yield می‌کند) تا pooling حفظ شود.
    بستن نهایی توسط close_all_connections() انجام می‌شود.
    """
    conn = get_connection()
    try:
        yield conn
    finally:
        # اتصال را بسته نمی‌کنیم؛ برای reuse نگه داشته می‌شود.
        pass


# ========================================================
# Init — ساخت جداول
# ========================================================
def init_db() -> None:
    conn = get_connection()
    cur = conn.cursor()
    schema_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if schema_version > DATABASE_SCHEMA_VERSION:
        conn.close()
        raise RuntimeError(
            "نسخه دیتابیس از نسخه پشتیبانی‌شده برنامه جدیدتر است."
        )

    # users
    cur.execute("""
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
            created_at TEXT NOT NULL
        )
    """)

    # projects
    cur.execute("""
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
            created_at TEXT NOT NULL
        )
    """)

    # project_members
    cur.execute("""
        CREATE TABLE IF NOT EXISTS project_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            username TEXT NOT NULL,
            added_at TEXT NOT NULL,
            UNIQUE(project_id, username)
        )
    """)

    # reports
    cur.execute("""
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
            created_at TEXT NOT NULL
        )
    """)

    # timesheets
    cur.execute("""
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
            created_at TEXT NOT NULL
        )
    """)

    # materials
    cur.execute("""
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

    # warehouse
    cur.execute("""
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

    # warehouse_transactions
    cur.execute("""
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

    # expenses
    cur.execute("""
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

    # files
    cur.execute("""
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

    # messages
    cur.execute("""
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

    # company
    cur.execute("""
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

    # active_sessions — تایمر کار (با جدول نشست‌های احراز هویت متفاوت است)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS active_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            project_id INTEGER,
            login_at TEXT NOT NULL,
            last_ping TEXT NOT NULL,
            is_active INTEGER DEFAULT 1
        )
    """)

    # ========================================================
    # کاربران، مجوزهای پویا، نشست و دستگاه
    # ========================================================
    cur.execute("""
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

    cur.execute("""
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

    cur.execute("""
        CREATE TABLE IF NOT EXISTS user_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_hash TEXT UNIQUE NOT NULL,
            username TEXT NOT NULL,
            platform TEXT NOT NULL DEFAULT 'windows',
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

    cur.execute("""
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

    # ---------------------------------------------------------------
    # ECACC — فایل‌های حساب مصرف‌شده (یک‌بارمصرف) و تاریخچه فعال‌سازی
    # ---------------------------------------------------------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS consumed_account_files (
            file_id TEXT PRIMARY KEY,
            device_id TEXT NOT NULL,
            username TEXT NOT NULL,
            issuer TEXT,
            account_mode TEXT,
            consumed_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS account_device_activations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            device_id TEXT NOT NULL,
            account_mode TEXT,
            file_id TEXT,
            issuer TEXT,
            status TEXT NOT NULL DEFAULT 'active',
            activated_at TEXT NOT NULL,
            revoked_at TEXT,
            revoked_by TEXT,
            UNIQUE(username, device_id, file_id)
        )
    """)

    # audit_log
    cur.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            action TEXT NOT NULL,
            object_type TEXT,
            object_id INTEGER,
            description TEXT,
            old_value TEXT,
            new_value TEXT,
            created_at TEXT NOT NULL
        )
    """)

    # app_settings
    cur.execute("""
        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT,
            updated_at TEXT
        )
    """)

    # notifications
    cur.execute("""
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

    # tasks
    cur.execute("""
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

    # customers
    cur.execute("""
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

    # material_requests
    cur.execute("""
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

    # invoices
    cur.execute("""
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
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers(id),
            FOREIGN KEY (project_id) REFERENCES projects(id)
        )
    """)

    # invoice_items
    cur.execute("""
        CREATE TABLE IF NOT EXISTS invoice_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_id INTEGER NOT NULL,
            description TEXT NOT NULL,
            quantity REAL DEFAULT 1,
            unit_price REAL DEFAULT 0,
            total REAL DEFAULT 0,
            item_type TEXT DEFAULT 'کالا',
            FOREIGN KEY (invoice_id) REFERENCES invoices(id)
                ON DELETE CASCADE
        )
    """)

    # ========================================================
    # حقوق و دستمزد (Payroll)
    # ========================================================
    cur.execute("""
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

    cur.execute("""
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

    cur.execute("""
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

    cur.execute("""
        CREATE TABLE IF NOT EXISTS payroll_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            rules_json TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT
        )
    """)

    cur.execute("""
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

    cur.execute("""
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

    cur.execute("""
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

    cur.execute("""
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

    cur.execute("""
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

    # وام و مساعده پرسنل + جدول اقساط با سررسید
    cur.execute("""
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

    cur.execute("""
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

    # مرخصی، غیبت و مأموریت پرسنل + مانده استحقاقی سالانه
    cur.execute("""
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

    cur.execute("""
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

    # کارگاه‌ها، ردیف‌های پیمان و تخصیص کارکنان
    cur.execute("""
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

    cur.execute("""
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

    cur.execute("""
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

    # پرونده پرسنلی: قراردادها، احکام کارگزینی، افراد تحت تکفل و سوابق استخدامی
    cur.execute("""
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

    cur.execute("""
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

    cur.execute("""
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

    cur.execute("""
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

    # محاسبات مزایا: عیدی، سنوات و حق اولاد
    cur.execute("""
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

    # معافیت‌های مالیاتی پرسنل و اسناد مالیاتی
    cur.execute("""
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

    cur.execute("""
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

    # تسویه‌حساب کارکنان
    cur.execute("""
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

    # ========================================================
    # sync_log — لاگ همگام‌سازی
    # ========================================================
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sync_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            sync_date TEXT NOT NULL,
            sync_type TEXT NOT NULL,
            records_count INTEGER DEFAULT 0,
            notes TEXT
        )
    """)

    conn.commit()

    # بهینه‌سازی دیتابیس: ایندکس‌های aggregation برای گزارش‌ها و داشبورد
    try:
        from electrocalc.data.db_optimizer import optimize_database
        optimize_database()
    except Exception:
        pass
    # ========================================================
    # مهاجرت‌ها
    # ========================================================
    cur.execute("PRAGMA table_info(users)")
    cols = [r[1] for r in cur.fetchall()]
    new_user_columns = {
        "avatar_path": "TEXT",
        "permissions": "TEXT",
        "job_title": "TEXT",
        "notes": "TEXT",
        "account_status": "TEXT NOT NULL DEFAULT 'active'",
        "last_login": "TEXT",
        "last_login_platform": "TEXT",
        "platform_windows": "INTEGER NOT NULL DEFAULT 1",
        "platform_android": "INTEGER NOT NULL DEFAULT 1",
        "is_superadmin": "INTEGER NOT NULL DEFAULT 0",
        "permissions_version": "INTEGER NOT NULL DEFAULT 1",
        "device_restriction": "INTEGER NOT NULL DEFAULT 0",
        "account_mode": "TEXT NOT NULL DEFAULT 'standard'",
        "bound_device_id": "TEXT",
        "failed_login_count": "INTEGER NOT NULL DEFAULT 0",
        "locked_until": "TEXT",
        "updated_at": "TEXT",
    }
    for column, definition in new_user_columns.items():
        if column not in cols:
            cur.execute(f"ALTER TABLE users ADD COLUMN {column} {definition}")

    # وضعیت جدید را از active قدیمی پر می‌کنیم؛ فقط برای ردیف‌هایی که هنوز
    # مقدار پیش‌فرض دارند تا وضعیت مسدود/بایگانی دست‌نخورده بماند.
    cur.execute("""
        UPDATE users
        SET account_status = CASE WHEN active = 1 THEN 'active' ELSE 'disabled' END
        WHERE account_status IS NULL OR account_status = ''
    """)

    cur.execute("PRAGMA table_info(active_sessions)")
    cols = [r[1] for r in cur.fetchall()]
    if "project_id" not in cols:
        cur.execute("ALTER TABLE active_sessions ADD COLUMN project_id INTEGER")

    cur.execute("PRAGMA table_info(audit_log)")
    audit_cols = [r[1] for r in cur.fetchall()]
    for column in ("ip_address", "platform", "device_id", "status"):
        if column not in audit_cols:
            cur.execute(f"ALTER TABLE audit_log ADD COLUMN {column} TEXT")

    # ستون‌های افزوده‌شده به پرونده پرسنلی و دوره‌ها/فیش‌های حقوقی
    cur.execute("PRAGMA table_info(employees)")
    employee_cols = [r[1] for r in cur.fetchall()]
    for column, definition in (
        ("phone", "TEXT"),
        ("tax_country", "TEXT DEFAULT 'IR'"),
        ("tax_year", "INTEGER DEFAULT 1403"),
        ("hire_date", "TEXT"),
        ("custom_settings_json", "TEXT"),
    ):
        if column not in employee_cols:
            cur.execute(
                f"ALTER TABLE employees ADD COLUMN {column} {definition}"
            )

    cur.execute("PRAGMA table_info(payroll_runs)")
    run_cols = [r[1] for r in cur.fetchall()]
    for column, definition in (
        ("project_id", "INTEGER"),
        ("total_allowances", "REAL DEFAULT 0"),
        ("total_deductions", "REAL DEFAULT 0"),
        ("is_locked", "INTEGER DEFAULT 0"),
    ):
        if column not in run_cols:
            cur.execute(
                f"ALTER TABLE payroll_runs ADD COLUMN {column} {definition}"
            )

    cur.execute("PRAGMA table_info(payroll_slips)")
    slip_cols = [r[1] for r in cur.fetchall()]
    for column, definition in (
        ("night_hours", "REAL DEFAULT 0"),
        ("night_amount", "REAL DEFAULT 0"),
        ("holiday_hours", "REAL DEFAULT 0"),
        ("holiday_amount", "REAL DEFAULT 0"),
        ("mission_hours", "REAL DEFAULT 0"),
        ("mission_amount", "REAL DEFAULT 0"),
        ("bonus_amount", "REAL DEFAULT 0"),
        ("commission_amount", "REAL DEFAULT 0"),
        ("items_detail_json", "TEXT"),
    ):
        if column not in slip_cols:
            cur.execute(
                f"ALTER TABLE payroll_slips ADD COLUMN {column} {definition}"
            )

    # پیوند رکوردهای حضور به درخواست مرخصی/مأموریت برای برگشت‌پذیری
    cur.execute("PRAGMA table_info(attendance_records)")
    attendance_cols = [r[1] for r in cur.fetchall()]
    if "leave_request_id" not in attendance_cols:
        cur.execute(
            "ALTER TABLE attendance_records ADD COLUMN leave_request_id INTEGER"
        )

    # جدول‌های حقوق در نسخه‌های قبلی ممکن است بدون UNIQUE employee/work_date
    # ساخته شده باشند. فقط در نبود رکورد تکراری ایندکس یکتا اضافه می‌شود تا
    # داده‌های تاریخی دست‌نخورده بمانند و ON CONFLICT سرویس همیشه معتبر باشد.
    try:
        attendance_exists = cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='attendance_records'"
        ).fetchone()
        if attendance_exists:
            duplicate_attendance = cur.execute(
                "SELECT 1 FROM attendance_records GROUP BY employee_id, work_date "
                "HAVING COUNT(*) > 1 LIMIT 1"
            ).fetchone()
            if not duplicate_attendance:
                cur.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS "
                    "idx_attendance_employee_date_unique "
                    "ON attendance_records(employee_id, work_date)"
                )
    except Exception:
        # If a legacy database contains conflicting attendance rows, preserve
        # them and let the service surface the conflict instead of dropping data.
        pass

    # جلوگیری از ثبت دو دوره برای یک سال/ماه در سطح دیتابیس. اگر داده تکراری
    # قدیمی وجود داشته باشد، ایندکس ساخته نمی‌شود تا مهاجرت متوقف نشود و
    # بررسی لایه سرویس همچنان فعال می‌ماند.
    try:
        duplicate = cur.execute(
            "SELECT 1 FROM payroll_runs GROUP BY year, month "
            "HAVING COUNT(*) > 1 LIMIT 1"
        ).fetchone()
        if not duplicate:
            cur.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "idx_payroll_runs_unique_period ON payroll_runs(year, month)"
            )
    except Exception:
        pass

    # ========================================================
    # Indexها
    # ========================================================
    indexes = [
        "CREATE INDEX IF NOT EXISTS idx_timesheets_user ON timesheets(username)",
        "CREATE INDEX IF NOT EXISTS idx_timesheets_date ON timesheets(work_date)",
        "CREATE INDEX IF NOT EXISTS idx_reports_author ON reports(author)",
        "CREATE INDEX IF NOT EXISTS idx_reports_date ON reports(report_date)",
        "CREATE INDEX IF NOT EXISTS idx_expenses_project ON expenses(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_expenses_user ON expenses(created_by)",
        "CREATE INDEX IF NOT EXISTS idx_invoices_project ON invoices(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices(status)",
        "CREATE INDEX IF NOT EXISTS idx_warehouse_trans_project ON warehouse_transactions(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(username)",
        "CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(username)",
        "CREATE INDEX IF NOT EXISTS idx_sync_log_user ON sync_log(username)",
        "CREATE INDEX IF NOT EXISTS idx_sync_log_date ON sync_log(sync_date)",
        "CREATE INDEX IF NOT EXISTS idx_user_permissions_user ON user_permissions(username)",
        "CREATE INDEX IF NOT EXISTS idx_user_sessions_user ON user_sessions(username)",
        "CREATE INDEX IF NOT EXISTS idx_user_sessions_token ON user_sessions(token_hash)",
        "CREATE INDEX IF NOT EXISTS idx_user_sessions_active ON user_sessions(revoked, expires_at)",
        "CREATE INDEX IF NOT EXISTS idx_user_devices_user ON user_devices(username, platform)",
        "CREATE INDEX IF NOT EXISTS idx_consumed_files_device ON consumed_account_files(device_id)",
        "CREATE INDEX IF NOT EXISTS idx_account_activations_user ON account_device_activations(username)",
        "CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at)",
        "CREATE INDEX IF NOT EXISTS idx_audit_platform ON audit_log(platform)",
        "CREATE INDEX IF NOT EXISTS idx_employees_code ON employees(personnel_code)",
        "CREATE INDEX IF NOT EXISTS idx_employees_status ON employees(status)",
        "CREATE INDEX IF NOT EXISTS idx_payroll_runs_period ON payroll_runs(year, month)",
        "CREATE INDEX IF NOT EXISTS idx_payroll_slips_run ON payroll_slips(payroll_run_id)",
        "CREATE INDEX IF NOT EXISTS idx_payroll_slips_emp ON payroll_slips(employee_id)",
        "CREATE INDEX IF NOT EXISTS idx_payroll_rules_code ON payroll_rules(rule_code)",
        "CREATE INDEX IF NOT EXISTS idx_payroll_rules_category ON payroll_rules(category)",
        "CREATE INDEX IF NOT EXISTS idx_attendance_emp_date ON attendance_records(employee_id, work_date)",
        "CREATE INDEX IF NOT EXISTS idx_salary_history_emp ON employee_salary_history(employee_id)",
        "CREATE INDEX IF NOT EXISTS idx_payroll_loans_emp ON payroll_loans(employee_id)",
        "CREATE INDEX IF NOT EXISTS idx_payroll_loans_status ON payroll_loans(status)",
        "CREATE INDEX IF NOT EXISTS idx_loan_installments_loan ON payroll_loan_installments(loan_id)",
        "CREATE INDEX IF NOT EXISTS idx_loan_installments_due ON payroll_loan_installments(due_date, status)",
        "CREATE INDEX IF NOT EXISTS idx_leave_requests_emp ON leave_requests(employee_id)",
        "CREATE INDEX IF NOT EXISTS idx_leave_requests_status ON leave_requests(status)",
        "CREATE INDEX IF NOT EXISTS idx_leave_requests_dates ON leave_requests(start_date, end_date)",
        "CREATE INDEX IF NOT EXISTS idx_leave_balances_emp ON leave_balances(employee_id, year)",
        "CREATE INDEX IF NOT EXISTS idx_workshops_status ON workshops(status)",
        "CREATE INDEX IF NOT EXISTS idx_contract_items_ws ON contract_items(workshop_id)",
        "CREATE INDEX IF NOT EXISTS idx_emp_assign_emp ON employee_work_assignments(employee_id)",
        "CREATE INDEX IF NOT EXISTS idx_emp_assign_ws ON employee_work_assignments(workshop_id)",
        "CREATE INDEX IF NOT EXISTS idx_emp_contracts ON employee_contracts(employee_id)",
        "CREATE INDEX IF NOT EXISTS idx_emp_decrees ON employee_decrees(employee_id)",
        "CREATE INDEX IF NOT EXISTS idx_emp_dependents ON employee_dependents(employee_id)",
        "CREATE INDEX IF NOT EXISTS idx_emp_history ON employee_history(employee_id)",
        "CREATE INDEX IF NOT EXISTS idx_payroll_benefits_emp ON payroll_benefits(employee_id, year)",
        "CREATE INDEX IF NOT EXISTS idx_tax_exemptions_emp ON tax_exemptions(employee_id)",
        "CREATE INDEX IF NOT EXISTS idx_tax_documents_emp ON tax_documents(employee_id, year)",
        "CREATE INDEX IF NOT EXISTS idx_emp_settlements ON employee_settlements(employee_id)",
    ]
    try:
        for sql in indexes:
            cur.execute(sql)
    except Exception:
        conn.rollback()
        conn.close()
        raise

    conn.commit()

    # ثبت کاتالوگ مجوزها و مهاجرت یک‌باره مجوزهای قدیمی.
    try:
        from electrocalc.auth import permissions as permissions_module
        permissions_module.bootstrap_permissions(conn)
        conn.execute(
            "PRAGMA user_version = {}".format(DATABASE_SCHEMA_VERSION)
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()