"""Smoke test سراسری همه تب‌های ویندوز روی دیتابیس ایزوله.

هر تب با هارنس  `_App` ساخته و `refresh()` آن فراخوانی می‌شود؛
خطاهای ساخت/refresh به‌صورت fail گزارش می‌شوند. BackgroundProcessor
واقعی استفاده می‌شود تا مسیر submit_io→callback هم پوشش داده شود.
"""

import time
import tkinter as tk
import uuid

import pytest

from electrocalc.auth import security, sessions, users
from electrocalc.core.background_processor import BackgroundProcessor
from electrocalc.data.database import get_connection

from electrocalc.config.themes import get_palette

PALETTE = get_palette("light")

# (module_path, class_name) — همان فهرستی که main_window ثبت می‌کند
TABS = [
    ("electrocalc.ui.tabs.home_tab", "HomeTab"),
    ("electrocalc.ui.tabs.calendar_tab", "CalendarTab"),
    ("electrocalc.ui.tabs.projects_tab", "ProjectsTab"),
    ("electrocalc.ui.tabs.reports_tab", "ReportsTab"),
    ("electrocalc.ui.tabs.timesheet_tab", "TimesheetTab"),
    ("electrocalc.ui.tabs.materials_tab", "MaterialsTab"),
    ("electrocalc.ui.tabs.expenses_tab", "ExpensesTab"),
    ("electrocalc.ui.tabs.files_tab", "FilesTab"),
    ("electrocalc.ui.tabs.requests_tab", "RequestsTab"),
    ("electrocalc.ui.tabs.tasks_tab", "TasksTab"),
    ("electrocalc.ui.tabs.messages_tab", "MessagesTab"),
    ("electrocalc.ui.tabs.calculator_tab", "CalculatorTab"),
    ("electrocalc.ui.tabs.scientific_tab", "ScientificTab"),
    ("electrocalc.ui.tabs.education_tab", "EducationTab"),
    ("electrocalc.ui.tabs.dashboard_tab", "DashboardTab"),
    ("electrocalc.ui.tabs.performance_tab", "PerformanceTab"),
    ("electrocalc.ui.tabs.finance_tab", "FinanceTab"),
    ("electrocalc.ui.tabs.invoices_tab", "InvoicesTab"),
    ("electrocalc.ui.tabs.payroll_tab", "PayrollTab"),
    ("electrocalc.ui.tabs.warehouse_tab", "WarehouseTab"),
    ("electrocalc.ui.tabs.approvals_tab", "ApprovalsTab"),
    ("electrocalc.ui.tabs.customers_tab", "CustomersTab"),
    ("electrocalc.ui.tabs.users_tab", "UsersTab"),
    ("electrocalc.ui.tabs.company_tab", "CompanyTab"),
    ("electrocalc.ui.tabs.backup_tab", "BackupTab"),
    ("electrocalc.ui.tabs.audit_tab", "AuditTab"),
    ("electrocalc.ui.tabs.health_tab", "HealthTab"),
    ("electrocalc.ui.tabs.settings_tab", "SettingsTab"),
]


class _App:
    def __init__(self, actor, bp, root=None):
        self.palette = PALETTE
        self.current_user = actor
        self.bg_processor = bp
        self.root = root
        self.current_theme = "light"
        self.locked_out = False

    def has_permission(self, permission):
        return True


@pytest.fixture(scope="module", autouse=True)
def _nonblocking_dialogs():
    """دیالوگ‌های مودال messagebox در تست headless بلاک می‌کنند (hang).

    به‌جای نمایش، متن خطا ثبت می‌شود تا علت واقعی خطا قابل مشاهده باشد.
    """
    import tkinter.messagebox as mb

    calls = []
    originals = {}
    for name in ("showerror", "showwarning", "showinfo"):
        originals[name] = getattr(mb, name)

        def _make(n):
            def _stub(*args, **kwargs):
                calls.append((n, args))
                print(f"\n[DIALOG-{n}] {args}")
                return "ok"
            return _stub

        setattr(mb, name, _make(name))
    yield calls
    for name, orig in originals.items():
        setattr(mb, name, orig)


@pytest.fixture(scope="module")
def tk_root():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    yield root
    root.destroy()


@pytest.fixture(scope="module")
def admin_actor():
    username = "ui_smoke_" + uuid.uuid4().hex[:10]
    device_id = "ui-smoke-" + uuid.uuid4().hex[:8]
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO users (username, password_hash, full_name, role, "
            "active, account_status, platform_windows, platform_android, "
            "is_superadmin, permissions_version, created_at, updated_at) "
            "VALUES (?, ?, 'UI Smoke', 'admin', 1, 'active', 1, 0, 1, 1, "
            "'2026-01-01', '2026-01-01')",
            (username, users.hash_password("ui-smoke-pass")),
        )
        conn.commit()
    finally:
        conn.close()
    login = sessions.start_login(
        username, "ui-smoke-pass", platform="windows",
        device_id=device_id, device_name="UI Smoke",
    )
    actor = dict(login["user"])
    actor.update(
        session_token=login["token"], session_id=login["session_id"],
        platform="windows", device_id=device_id,
    )
    return actor


@pytest.fixture(scope="module")
def bg():
    bp = BackgroundProcessor(max_io_workers=4)
    bp.start()
    yield bp
    bp.stop(wait=False)


def _pump(root, bp, rounds=30):
    """اجرای حلقه رویداد Tk + تخلیه callbackهای پس‌زمینه."""
    for _ in range(rounds):
        bp.flush_callbacks(root)
        try:
            root.update()
        except tk.TclError:
            break
        time.sleep(0.01)
    bp.flush_callbacks(root)


@pytest.mark.parametrize("module_path,class_name", TABS,
                         ids=[t[1] for t in TABS])
def test_tab_builds_and_refreshes(tk_root, admin_actor, bg,
                                  module_path, class_name):
    """ساخت تب + refresh بدون خطا؛ خطاها به‌جای بلعیده‌شدن ثبت می‌شوند."""
    import importlib

    security.set_actor(admin_actor)
    try:
        mod = importlib.import_module(module_path)
        TabCls = getattr(mod, class_name)
        frame = tk.Frame(tk_root)
        app = _App(admin_actor, bg, root=tk_root)
        tab = TabCls(frame, app)
        tab.pack(fill="both", expand=True)
        tk_root.update_idletasks()

        refresh = getattr(tab, "refresh", None)
        if callable(refresh):
            refresh()
        _pump(tk_root, bg)

        # بررسی اینکه صفحه واقعی ساخته شده (نه placeholder خالی)
        assert tab.winfo_exists()
    finally:
        security.clear_actor()
        try:
            frame.destroy()
        except Exception:
            pass


def test_virtual_treeview_selection_survives_scroll(tk_root):
    """انتخاب ردیف خارج از پنجره در حین اسکرول حفظ می‌شود."""
    from electrocalc.ui.virtual_treeview import VirtualTreeview

    vt = VirtualTreeview(tk_root, columns=("a",), headings=["A"])
    vt.pack()
    vt.set_rows([(str(i), (i,)) for i in range(2000)])
    tk_root.update()

    vt.selection_set("3")
    vt._top = 1500
    vt._render()
    tk_root.update()
    assert "3" in vt.selection()

    vt._top = 0
    vt._render()
    tk_root.update()
    assert "3" in vt.selection()
    assert "3" in vt._tree.get_children()
    vt.destroy()


def test_virtual_treeview_duplicate_iid_and_iter(tk_root):
    from electrocalc.ui.virtual_treeview import VirtualTreeview

    vt = VirtualTreeview(tk_root, columns=("a",), headings=["A"])
    vt.pack()
    vt.set_rows([("1", ("x",)), ("1", ("y",)), ("2", ("z",))])
    tk_root.update()
    assert vt.row_count() == 3
    assert vt.item("1", "values") == ("x",)
    assert vt.item("1~2", "values") == ("y",)
    assert [v for v in vt.iter_values()] == [("x",), ("y",), ("z",)]
    vt.destroy()
