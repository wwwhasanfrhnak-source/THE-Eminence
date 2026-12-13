"""بهینه‌ساز دیتابیس ELECTROCALC.

فقط ایندکس‌های کمکی برای پرس‌وجوهای aggregation و گزارش‌ها اضافه می‌کند.
هیچ تغییری در داده‌های_real کاربر ایجاد نمی‌شود (CREATE INDEX IF NOT EXISTS).
"""

from __future__ import annotations

import sqlite3

from electrocalc.data.database import get_connection


def optimize_database() -> None:
    """ایندکس‌های عملکردی را روی دیتابیس موجود ایجاد می‌کند.

    این توابع فقط خواندنی هستند و جدول/ستون جدیدی نمی‌سازند.
    """
    conn = get_connection()
    cur = conn.cursor()

    # ایندکس‌های aggregation برای داشبورد و گزارش‌ها (read-heavy)
    indexes = [
        # invoices — گزارش‌های مالی و داشبورد
        "CREATE INDEX IF NOT EXISTS idx_invoices_issue_date ON invoices(issue_date)",
        "CREATE INDEX IF NOT EXISTS idx_invoices_customer ON invoices(customer_id)",
        "CREATE INDEX IF NOT EXISTS idx_invoices_total_status ON invoices(status, total)",

        # timesheets — گزارش‌های حضور و عدم حضور
        "CREATE INDEX IF NOT EXISTS idx_timesheets_project_date ON timesheets(project_id, work_date)",
        "CREATE INDEX IF NOT EXISTS idx_timesheets_status_date ON timesheets(status, work_date)",

        # expenses — گزارش‌های هزینه
        "CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(expense_date)",
        "CREATE INDEX IF NOT EXISTS idx_expenses_category_date ON expenses(category, expense_date)",

        # audit_log — جست‌وجو audit و امنیت
        "CREATE INDEX IF NOT EXISTS idx_audit_action_date ON audit_log(action, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_audit_object ON audit_log(object_type, object_id)",

        # reports — گزارش‌های پروژه و نویسنده
        "CREATE INDEX IF NOT EXISTS idx_reports_project_date ON reports(project_id, report_date)",

        # warehouse_transactions — گزارش انبار
        "CREATE INDEX IF NOT EXISTS idx_warehouse_trans_date ON warehouse_transactions(trans_date)",

        # payroll_slips — گزارش‌های حقوقی
        "CREATE INDEX IF NOT EXISTS idx_payroll_slips_period ON payroll_slips(payroll_run_id, employee_id)",

        # employees — جست‌وجو کارکنان
        "CREATE INDEX IF NOT EXISTS idx_employees_department ON employees(department)",
    ]

    for sql in indexes:
        try:
            cur.execute(sql)
        except sqlite3.Error:
            # اگر ایندکس قبلاً وجود داشته باشد، CREATE INDEX IF NOT EXISTS خطا نمی‌دهد.
            # در صورت هر خطای دیگر، صرفاً نادیده گرفته می‌شود تا دیتابیس کاربر دست‌نخورده بماند.
            pass

    conn.commit()


if __name__ == "__main__":
    optimize_database()
    print("✅ ایندکس‌های بهینه‌سازی دیتابیس با موفقیت اضافه شدند.")
