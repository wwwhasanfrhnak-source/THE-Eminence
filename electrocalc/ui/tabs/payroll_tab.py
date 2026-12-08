"""تب حقوق و دستمزد (Payroll) — مدیریت پرسنل، تنظیمات مالیات و بیمه، صدور و چاپ فیش حقوقی."""

import json
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

from electrocalc.core import payroll as pr
from electrocalc.ui.font_system import fa, mono
from electrocalc.ui.design_system import icon_button, pill_button
from electrocalc.ui.premium_components import (
    KpiCard,
    PageHeader,
    SurfaceCard,
    SegmentedControl,
    money_text,
)
from electrocalc.ui.scrollable_frame import ScrollableFrame


class PayrollTab(ScrollableFrame):
    def __init__(self, parent, app):
        palette = app.palette
        super().__init__(parent, padding=18, bg=palette["bg"])
        self.app = app
        self.palette = palette
        self.current_user = dict(app.current_user) if app.current_user else {}

        self.current_tab = "runs"
        self.selected_run_id = None
        self._kpi_cards = {}

        self._LOAN_STATUS_LABELS = {
            "active": "فعال", "completed": "تسویه‌شده",
            "cancelled": "لغوشده", "pending": "در انتظار",
        }
        self._INSTALLMENT_STATUS_LABELS = {
            "pending": "در انتظار", "partial": "پرداخت جزئی",
            "paid": "پرداخت‌شده", "overdue": "معوق",
        }

        self._build_ui()
        self._refresh()

    # ====================================================
    # ساخت رابط کاربری اصلی
    # ====================================================
    def _build_ui(self):
        p = self.palette
        host = self.inner

        # سربرگ
        header = PageHeader(
            host, p,
            title="حقوق و دستمزد",
            subtitle="مدیریت پرونده پرسنل، قوانین مالیات و بیمه، صدور و چاپ فیش حقوقی",
            eyebrow="سیستم منابع انسانی و مالی",
        )
        header.pack(fill="x", pady=(0, 14))

        # دکمه‌های عملیاتی سربرگ
        icon_button(
            header.actions, "excel", self._export_excel,
            bg="#10b981", font=fa(10, "semibold"),
            relief="flat", padx=12, pady=4, size=(18, 18),
        ).pack(side="left", padx=4)

        icon_button(
            header.actions, "pdf", self._export_payslip_pdf,
            bg="#ef4444", font=fa(10, "semibold"),
            relief="flat", padx=12, pady=4, size=(18, 18),
        ).pack(side="left", padx=4)

        # دکمه ایجاد دوره جدید
        self.btn_new_run = pill_button(header.actions, "دوره حقوق جدید", command=self._show_new_run_dialog)
        self.btn_new_run.pack(side="left", padx=4)

        # دکمه ایجاد پرسنل جدید
        self.btn_new_emp = pill_button(header.actions, "پرسنل جدید", command=self._show_new_employee_dialog)
        self.btn_new_emp.pack(side="left", padx=4)

        # کنترل سگمنتد تب‌ها
        self.segments = SegmentedControl(
            header.actions, p,
            options=[
                ("runs", "دوره‌ها و فیش‌ها"),
                ("employees", "پرسنل"),
                ("attendance", "حضور و شیفت"),
                ("loans", "وام و مساعده"),
                ("rules", "قوانین و فرمول"),
                ("reports", "گزارش‌ها"),
                ("settings", "تنظیمات"),
            ],
            value="runs",
            command=self._switch_sub_tab,
        )
        self.segments.pack(side="left", padx=(4, 8))

        # کارت‌های شاخص (KPI Cards)
        kpi_grid = tk.Frame(host, bg=p["bg"])
        kpi_grid.pack(fill="x", pady=(0, 14))
        for col in range(4):
            kpi_grid.columnconfigure(col, weight=1)

        cards_def = [
            ("total_net", "جمع خالص پرداختی", "💵", p["success"]),
            ("total_tax", "مالیات کل", "📊", p["warning"]),
            ("total_ins", "بیمه کارمند/کارفرما", "🛡️", p["info"]),
            ("emp_count", "تعداد پرسنل", "👥", p["accent"]),
        ]
        for col, (key, title, icon, accent) in enumerate(cards_def):
            card = KpiCard(
                kpi_grid, p, title=title, value="—",
                caption="خلاصه وضعیت دوره‌ها", icon=icon,
                accent=accent, series=[0, 0],
            )
            card.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 3 else 6, 0))
            self._kpi_cards[key] = card

        # فریم اصلی محتوای زیرتب‌ها
        self.content_container = tk.Frame(host, bg=p["bg"])
        self.content_container.pack(fill="both", expand=True)

        self._build_runs_view()
        self._build_employees_view()
        self._build_attendance_view()
        self._build_loans_view()
        self._build_rules_view()
        self._build_reports_view()
        self._build_config_view()
        self._apply_permission_visibility()

        self._switch_sub_tab("runs")

    # ====================================================
    # ۱) زیرتب دوره‌ها و فیش‌های حقوقی (Runs & Slips)
    # ====================================================
    def _build_runs_view(self):
        p = self.palette
        self.runs_frame = tk.Frame(self.content_container, bg=p["bg"])

        # بخش انتخاب دوره حقوق
        top_bar = SurfaceCard(self.runs_frame, p, title="دوره‌های حقوق و دستمزد", height=70)
        top_bar.pack(fill="x", pady=(0, 10))

        bar_inner = tk.Frame(top_bar, bg=p["card"])
        bar_inner.pack(fill="x", padx=10, pady=8)

        tk.Label(bar_inner, text="انتخاب دوره حقوق:", font=fa(10, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=6)

        self.run_combo_var = tk.StringVar()
        self.run_combo = ttk.Combobox(bar_inner, textvariable=self.run_combo_var, state="readonly", font=fa(9), width=35)
        self.run_combo.pack(side="right", padx=6)
        self.run_combo.bind("<<ComboboxSelected>>", self._on_run_selected)

        self.btn_calc_slip = pill_button(bar_inner, "محاسبه/ثبت فیش پرسنل", command=self._show_add_slip_dialog)
        self.btn_calc_slip.pack(side="left", padx=4)

        self.btn_approve_run = pill_button(bar_inner, "تأیید دوره", command=self._approve_current_run)
        self.btn_approve_run.pack(side="left", padx=4)

        self.btn_mark_paid = pill_button(bar_inner, "ثبت پرداخت", command=self._mark_current_run_paid)
        self.btn_mark_paid.pack(side="left", padx=4)

        self.btn_del_run = icon_button(
            bar_inner, "delete",
            text="حذف دوره",
            font=fa(9, "bold"), bg=p["danger"], fg="#ffffff",
            bd=0, relief="flat", cursor="hand2", padx=10, pady=4,
            command=self._delete_current_run, size=(22, 22),
        )
        self.btn_del_run.pack(side="left", padx=4)

        # جدول فیش‌های حقوقی
        table_card = SurfaceCard(self.runs_frame, p, title="فیش‌های حقوقی این دوره", subtitle="لیست فیش‌های صادره به تفکیک پرسنل")
        table_card.pack(fill="both", expand=True)

        cols = (
            "personnel_code", "full_name", "base_salary", "worked_days",
            "overtime_hours", "gross_salary", "employee_insurance", "tax_amount",
            "total_deductions", "net_salary", "status"
        )
        self.slips_tree = ttk.Treeview(table_card, columns=cols, show="headings", height=12)

        headings = {
            "personnel_code": "کد پرسنلی",
            "full_name": "نام پرسنل",
            "base_salary": "حقوق پایه",
            "worked_days": "کارکرد (روز)",
            "overtime_hours": "اضافه‌کار (ساعت)",
            "gross_salary": "ناخالص حقوق",
            "employee_insurance": "بیمه سهم کارمند",
            "tax_amount": "مالیات",
            "total_deductions": "جمع کسورات",
            "net_salary": "خالص پرداختی",
            "status": "وضعیت",
        }
        for c, h in headings.items():
            self.slips_tree.heading(c, text=h)
            w = 120 if "salary" in c or "deduction" in c or "gross" in c or "net" in c or "insurance" in c else 95
            self.slips_tree.column(c, width=w, anchor="center")

        scroll_y = ttk.Scrollbar(table_card, orient="vertical", command=self.slips_tree.yview)
        self.slips_tree.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side="left", fill="y")
        self.slips_tree.pack(fill="both", expand=True, padx=8, pady=8)

        # منوی کلیک راست یا دو کلیک برای چاپ فیش
        self.slips_tree.bind("<Double-1>", lambda _: self._export_payslip_pdf())

    # ====================================================
    # ۲) زیرتب پرونده پرسنل (Employees)
    # ====================================================
    def _build_employees_view(self):
        p = self.palette
        self.employees_frame = tk.Frame(self.content_container, bg=p["bg"])

        top_bar = SurfaceCard(self.employees_frame, p, title="مدیریت و پرونده‌های پرسنلی", height=70)
        top_bar.pack(fill="x", pady=(0, 10))

        bar_inner = tk.Frame(top_bar, bg=p["card"])
        bar_inner.pack(fill="x", padx=10, pady=8)

        tk.Label(bar_inner, text="جست‌وجو:", font=fa(10, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=6)
        self.emp_search_var = tk.StringVar()
        self.emp_search_entry = tk.Entry(bar_inner, textvariable=self.emp_search_var, font=fa(9), width=25)
        self.emp_search_entry.pack(side="right", padx=6)
        self.emp_search_entry.bind("<KeyRelease>", lambda _: self._refresh_employees())

        self.btn_edit_emp = icon_button(
            bar_inner, "edit",
            text="ویرایش",
            font=fa(9, "bold"), bg="#f59e0b", fg="#ffffff",
            bd=0, relief="flat", cursor="hand2", padx=10, pady=4,
            command=self._edit_selected_employee, size=(22, 22),
        )
        self.btn_edit_emp.pack(side="left", padx=4)

        self.btn_salary_history = icon_button(
            bar_inner, "view",
            text="سوابق حقوق",
            font=fa(9, "bold"), bg="#6366f1", fg="#ffffff",
            bd=0, relief="flat", cursor="hand2", padx=10, pady=4,
            command=self._show_salary_history_dialog, size=(22, 22),
        )
        self.btn_salary_history.pack(side="left", padx=4)

        self.btn_del_emp = icon_button(
            bar_inner, "delete",
            text="حذف پرسنل",
            font=fa(9, "bold"), bg=p["danger"], fg="#ffffff",
            bd=0, relief="flat", cursor="hand2", padx=10, pady=4,
            command=self._delete_selected_employee, size=(22, 22),
        )
        self.btn_del_emp.pack(side="left", padx=4)

        table_card = SurfaceCard(self.employees_frame, p, title="لیست پرسنل شرکت")
        table_card.pack(fill="both", expand=True)

        cols = ("id", "personnel_code", "full_name", "job_title", "department", "base_salary", "phone", "status")
        self.emp_tree = ttk.Treeview(table_card, columns=cols, show="headings", height=14)

        headings = {
            "id": "شناسه",
            "personnel_code": "کد پرسنلی",
            "full_name": "نام و خانوادگی",
            "job_title": "سمت شغلی",
            "department": "بخش/واحد",
            "base_salary": "حقوق پایه",
            "phone": "شماره تماس",
            "status": "وضعیت",
        }
        for c, h in headings.items():
            self.emp_tree.heading(c, text=h)
            self.emp_tree.column(c, width=110, anchor="center")

        scroll_y = ttk.Scrollbar(table_card, orient="vertical", command=self.emp_tree.yview)
        self.emp_tree.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side="left", fill="y")
        self.emp_tree.pack(fill="both", expand=True, padx=8, pady=8)

    # ====================================================
    # ۳) زیرتب حضور و غیاب / شیفت‌ها
    # ====================================================
    def _build_attendance_view(self):
        p = self.palette
        self.attendance_frame = tk.Frame(self.content_container, bg=p["bg"])

        form_card = SurfaceCard(self.attendance_frame, p, title="ثبت کارکرد روزانه", subtitle="ورود، خروج، اضافه‌کاری، شب‌کاری، تعطیلی و ماموریت")
        form_card.pack(fill="x", pady=(0, 10))

        form = tk.Frame(form_card, bg=p["card"], padx=12, pady=10)
        form.pack(fill="x")

        self.att_emp_var = tk.StringVar()
        self.att_date_var = tk.StringVar(value=__import__("datetime").date.today().isoformat())
        self.att_worked_var = tk.StringVar(value="8")
        self.att_overtime_var = tk.StringVar(value="0")
        self.att_night_var = tk.StringVar(value="0")
        self.att_holiday_var = tk.StringVar(value="0")
        self.att_mission_var = tk.StringVar(value="0")
        self.att_delay_var = tk.StringVar(value="0")
        self.att_leave_var = tk.StringVar(value="0")
        self.att_absence_var = tk.StringVar(value="0")
        self.att_notes_var = tk.StringVar()

        labels = [
            ("انتخاب پرسنل", self.att_emp_var, "combobox"),
            ("تاریخ کارکرد", self.att_date_var, "entry"),
            ("ساعات کارکرد", self.att_worked_var, "entry"),
            ("اضافه‌کاری", self.att_overtime_var, "entry"),
            ("شب‌کاری", self.att_night_var, "entry"),
            ("تعطیلی", self.att_holiday_var, "entry"),
            ("ماموریت", self.att_mission_var, "entry"),
            ("تأخیر (دقیقه)", self.att_delay_var, "entry"),
            ("مرخصی (ساعت)", self.att_leave_var, "entry"),
            ("غیبت (ساعت)", self.att_absence_var, "entry"),
        ]
        for idx, (label, var, kind) in enumerate(labels):
            cell = tk.Frame(form, bg=p["card"])
            cell.grid(row=idx // 5, column=idx % 5, sticky="nsew", padx=4, pady=4)
            form.columnconfigure(idx % 5, weight=1)
            tk.Label(cell, text=label, font=fa(8, "semibold"), bg=p["card"], fg=p["muted"], anchor="e").pack(fill="x")
            if kind == "combobox":
                self.att_emp_combo = ttk.Combobox(cell, textvariable=var, state="readonly", font=fa(9))
                self.att_emp_combo.pack(fill="x", pady=(2, 0))
            else:
                tk.Entry(cell, textvariable=var, font=fa(9)).pack(fill="x", pady=(2, 0))

        action_row = tk.Frame(form_card, bg=p["card"])
        action_row.pack(fill="x", padx=12, pady=(0, 10))
        self.btn_save_attendance = pill_button(action_row, "ذخیره کارکرد", command=self._save_attendance_record)
        self.btn_save_attendance.pack(side="right", padx=4)
        self.btn_shift = icon_button(action_row, "view", text="مدیریت شیفت‌ها", font=fa(9, "bold"), bg=p["accent"], fg="#ffffff", bd=0, relief="flat", padx=12, pady=5, command=self._show_shift_dialog, size=(22, 22))
        self.btn_shift.pack(side="right", padx=4)

        table_card = SurfaceCard(self.attendance_frame, p, title="سوابق حضور و غیاب", subtitle="فیلتر بر اساس بازه تاریخ")
        table_card.pack(fill="both", expand=True)
        filter_row = tk.Frame(table_card, bg=p["card"])
        filter_row.pack(fill="x", padx=10, pady=(8, 0))
        self.att_start_var = tk.StringVar(value=__import__("datetime").date.today().replace(day=1).isoformat())
        self.att_end_var = tk.StringVar(value=__import__("datetime").date.today().isoformat())
        tk.Label(filter_row, text="از تاریخ:", font=fa(8, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=4)
        tk.Entry(filter_row, textvariable=self.att_start_var, width=12, font=fa(9)).pack(side="right", padx=4)
        tk.Label(filter_row, text="تا تاریخ:", font=fa(8, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=4)
        tk.Entry(filter_row, textvariable=self.att_end_var, width=12, font=fa(9)).pack(side="right", padx=4)
        icon_button(filter_row, "view", text="نمایش", font=fa(9), bg=p["accent"], fg="#ffffff", bd=0, relief="flat", padx=10, pady=4, command=self._refresh_attendance, size=(22, 22)).pack(side="left", padx=6)

        cols = ("employee", "date", "worked", "overtime", "night", "holiday", "mission", "delay", "leave", "absence")
        self.att_tree = ttk.Treeview(table_card, columns=cols, show="headings", height=12)
        headings = {
            "employee": "پرسنل", "date": "تاریخ", "worked": "کارکرد", "overtime": "اضافه‌کاری",
            "night": "شب‌کاری", "holiday": "تعطیلی", "mission": "ماموریت", "delay": "تأخیر",
            "leave": "مرخصی", "absence": "غیبت",
        }
        for col, title in headings.items():
            self.att_tree.heading(col, text=title)
            self.att_tree.column(col, width=95, anchor="center")
        scroll_y = ttk.Scrollbar(table_card, orient="vertical", command=self.att_tree.yview)
        self.att_tree.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side="left", fill="y")
        self.att_tree.pack(fill="both", expand=True, padx=8, pady=8)

    def _save_attendance_record(self):
        try:
            emp_label = self.att_emp_var.get()
            employees = pr.list_employees(user=self.current_user)
            emp = next((e for e in employees if f"{e['full_name']} ({e['personnel_code']})" == emp_label or e["personnel_code"] == emp_label), None)
            if not emp:
                raise ValueError("پرسنل معتبر انتخاب نشده است.")
            pr.save_attendance_record(
                {
                    "employee_id": emp["id"],
                    "work_date": self.att_date_var.get().strip(),
                    "worked_hours": float(self.att_worked_var.get() or 0),
                    "overtime_hours": float(self.att_overtime_var.get() or 0),
                    "night_hours": float(self.att_night_var.get() or 0),
                    "holiday_hours": float(self.att_holiday_var.get() or 0),
                    "mission_hours": float(self.att_mission_var.get() or 0),
                    "delay_minutes": float(self.att_delay_var.get() or 0),
                    "leave_hours": float(self.att_leave_var.get() or 0),
                    "absence_hours": float(self.att_absence_var.get() or 0),
                    "notes": self.att_notes_var.get().strip(),
                },
                user=self.current_user,
            )
            self._refresh_attendance()
            messagebox.showinfo("موفقیت", "کارکرد ثبت شد.")
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))

    def _refresh_attendance(self):
        employees = pr.list_employees(user=self.current_user)
        labels = [f"{e['full_name']} ({e['personnel_code']})" for e in employees]
        self.att_emp_combo["values"] = labels
        if labels and not self.att_emp_var.get():
            self.att_emp_var.set(labels[0])
        name_by_id = {e["id"]: e["full_name"] for e in employees}
        records = pr.list_attendance_records(
            start_date=self.att_start_var.get().strip() or None,
            end_date=self.att_end_var.get().strip() or None,
            user=self.current_user,
        )
        for item in self.att_tree.get_children():
            self.att_tree.delete(item)
        for row in records:
            self.att_tree.insert("", "end", values=(
                name_by_id.get(row["employee_id"], row["employee_id"]), row["work_date"],
                row.get("worked_hours"), row.get("overtime_hours"), row.get("night_hours"),
                row.get("holiday_hours"), row.get("mission_hours"), row.get("delay_minutes"),
                row.get("leave_hours"), row.get("absence_hours"),
            ))

    def _show_shift_dialog(self):
        shifts = pr.list_shifts(user=self.current_user)
        text = "\n".join(f"{s['title']} | {s['start_time']} تا {s['end_time']} | {s['standard_hours']} ساعت" for s in shifts) or "هیچ شیفتی تعریف نشده است."
        messagebox.showinfo("شیفت‌ها", text)

    # ====================================================
    # ۴) زیرتب قوانین و فرمول‌ها
    # ====================================================
    def _build_rules_view(self):
        p = self.palette
        self.rules_frame = tk.Frame(self.content_container, bg=p["bg"])
        card = SurfaceCard(self.rules_frame, p, title="قوانین حقوق و دستمزد", subtitle="تعریف فرمول، درصد، مبلغ ثابت و پله‌های قابل تنظیم")
        card.pack(fill="both", expand=True)
        bar = tk.Frame(card, bg=p["card"], padx=10, pady=8)
        bar.pack(fill="x")
        self.btn_new_rule = pill_button(bar, "قاعده جدید", command=lambda: self._show_rule_dialog())
        self.btn_new_rule.pack(side="left", padx=4)
        self.btn_edit_rule = icon_button(bar, "edit", text="ویرایش", font=fa(9, "bold"), bg="#f59e0b", fg="#ffffff", bd=0, relief="flat", padx=10, pady=4, command=self._edit_selected_rule, size=(22, 22))
        self.btn_edit_rule.pack(side="left", padx=4)
        self.btn_delete_rule = icon_button(bar, "delete", text="حذف", font=fa(9, "bold"), bg=p["danger"], fg="#ffffff", bd=0, relief="flat", padx=10, pady=4, command=self._delete_selected_rule, size=(22, 22))
        self.btn_delete_rule.pack(side="left", padx=4)

        cols = ("id", "rule_code", "title", "category", "rule_type", "fixed_amount", "percentage_rate", "is_enabled", "start_date", "end_date")
        self.rules_tree = ttk.Treeview(card, columns=cols, show="headings", height=16)
        headings = {"id": "شناسه", "rule_code": "کد", "title": "عنوان", "category": "دسته", "rule_type": "نوع", "fixed_amount": "مبلغ ثابت", "percentage_rate": "درصد", "is_enabled": "فعال", "start_date": "شروع", "end_date": "پایان"}
        for col, title in headings.items():
            self.rules_tree.heading(col, text=title)
            self.rules_tree.column(col, width=100, anchor="center")
        scroll_y = ttk.Scrollbar(card, orient="vertical", command=self.rules_tree.yview)
        self.rules_tree.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side="left", fill="y")
        self.rules_tree.pack(fill="both", expand=True, padx=8, pady=8)

    def _refresh_rules(self):
        for item in self.rules_tree.get_children():
            self.rules_tree.delete(item)
        for rule in pr.list_payroll_rules(include_inactive=True, user=self.current_user):
            self.rules_tree.insert("", "end", iid=str(rule["id"]), values=(
                rule["id"], rule["rule_code"], rule["title"], rule["category"], rule["rule_type"],
                money_text(rule.get('fixed_amount') or 0)
                if rule.get("rule_type") == "fixed" else rule.get("fixed_amount"),
                rule.get("percentage_rate"), "بله" if rule.get("is_enabled") else "خیر",
                rule.get("start_date") or "", rule.get("end_date") or "",
            ))

    def _selected_rule(self):
        sel = self.rules_tree.selection()
        if not sel:
            messagebox.showwarning("هشدار", "یک قاعده را انتخاب کنید.")
            return None
        return pr.get_payroll_rule(int(sel[0]), user=self.current_user)

    def _edit_selected_rule(self):
        rule = self._selected_rule()
        if rule:
            self._show_rule_dialog(rule)

    def _delete_selected_rule(self):
        rule = self._selected_rule()
        if not rule:
            return
        if not messagebox.askyesno("تأیید", f"قاعده «{rule.get('title')}» حذف شود؟", parent=self):
            return
        try:
            pr.delete_payroll_rule(rule["id"], user=self.current_user)
            self._refresh_rules()
            messagebox.showinfo("موفقیت", "قاعده حذف شد.")
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))

    def _show_rule_dialog(self, rule=None):
        d = tk.Toplevel(self)
        d.title("ویرایش قاعده" if rule else "قاعده جدید")
        d.geometry("560x620")
        d.grab_set()
        p = self.palette
        d.config(bg=p["bg"])
        fields = [
            ("rule_code", "کد قاعده:", rule.get("rule_code", "") if rule else ""),
            ("title", "عنوان:", rule.get("title", "") if rule else ""),
            ("category", "دسته (earning/deduction/tax/insurance/bonus/commission):", rule.get("category", "earning") if rule else "earning"),
            ("rule_type", "نوع (fixed/percentage/bracket/formula):", rule.get("rule_type", "fixed") if rule else "fixed"),
            ("fixed_amount", "مبلغ ثابت:", str(rule.get("fixed_amount", 0) or 0) if rule else "0"),
            ("percentage_rate", "درصد (۰ تا ۱):", str(rule.get("percentage_rate", 0) or 0) if rule else "0"),
            ("base_variable", "متغیر پایه:", rule.get("base_variable", "base_salary") if rule else "base_salary"),
            ("formula_expression", "فرمول:", rule.get("formula_expression", "") if rule else ""),
            ("brackets_json", "پله‌ها JSON:", json.dumps(json.loads(rule.get("brackets_json") or "[]"), ensure_ascii=False) if rule else "[]"),
            ("exemption_amount", "معافیت:", str(rule.get("exemption_amount", 0) or 0) if rule else "0"),
            ("target_type", "هدف (all/employee/department/employment_type):", rule.get("target_type", "all") if rule else "all"),
            ("target_value", "مقدار هدف:", rule.get("target_value", "") if rule else ""),
            ("start_date", "تاریخ شروع YYYY-MM-DD:", rule.get("start_date", "") if rule else ""),
            ("end_date", "تاریخ پایان YYYY-MM-DD:", rule.get("end_date", "") if rule else ""),
        ]
        vars_map = {}
        for key, label, value in fields:
            row = tk.Frame(d, bg=p["bg"])
            row.pack(fill="x", padx=15, pady=3)
            tk.Label(row, text=label, font=fa(8, "bold"), bg=p["bg"], fg=p["text"], width=28, anchor="e").pack(side="right")
            var = tk.StringVar(value=value)
            tk.Entry(row, textvariable=var, font=fa(9), width=34).pack(side="right", padx=6)
            vars_map[key] = var
        enabled_var = tk.BooleanVar(value=bool(rule.get("is_enabled", 1)) if rule else True)
        tk.Checkbutton(d, text="فعال", variable=enabled_var, bg=p["bg"], fg=p["text"], font=fa(9)).pack(anchor="e", padx=15, pady=4)

        def _save():
            try:
                data = {key: var.get().strip() for key, var in vars_map.items()}
                data["id"] = rule["id"] if rule else None
                data["is_enabled"] = enabled_var.get()
                data["is_taxable"] = bool(rule.get("is_taxable")) if rule else False
                data["is_insurable"] = bool(rule.get("is_insurable")) if rule else False
                if data["rule_type"] == "bracket":
                    data["brackets"] = json.loads(data.pop("brackets_json"))
                else:
                    data.pop("brackets_json", None)
                for numeric in ("fixed_amount", "percentage_rate", "exemption_amount"):
                    data[numeric] = float(data[numeric] or 0)
                pr.save_payroll_rule(data, user=self.current_user)
                d.destroy()
                self._refresh_rules()
            except Exception as exc:
                messagebox.showerror("خطا", str(exc))
        pill_button(d, "ذخیره قاعده", command=_save).pack(pady=15)

    # ====================================================
    # نمای وام‌ها و اقساط
    # ====================================================
    def _build_loans_view(self):
        p = self.palette
        self.loans_frame = tk.Frame(self.content_container, bg=p["bg"])
        top_bar = tk.Frame(self.loans_frame, bg=p["bg"])
        top_bar.pack(fill="x", padx=10, pady=(10, 4))
        bar_inner = tk.Frame(top_bar, bg=p["card"], padx=10, pady=8)
        bar_inner.pack(fill="x")

        tk.Label(bar_inner, text="پرسنل:", font=fa(9, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=4)
        self.loan_emp_var = tk.StringVar(value="همه پرسنل")
        self.loan_emp_combo = ttk.Combobox(bar_inner, textvariable=self.loan_emp_var, state="readonly", font=fa(9), width=30)
        self.loan_emp_combo.pack(side="right", padx=4)
        self.loan_emp_combo.bind("<<ComboboxSelected>>", lambda _: self._refresh_loans())

        self.loan_status_var = tk.StringVar(value="همه")
        self.loan_status_combo = ttk.Combobox(
            bar_inner, textvariable=self.loan_status_var,
            values=["همه", "فعال", "تسویه‌شده", "لغوشده"], state="readonly",
            font=fa(9), width=14,
        )
        self.loan_status_combo.pack(side="right", padx=4)
        self.loan_status_combo.bind("<<ComboboxSelected>>", lambda _: self._refresh_loans())

        self.btn_new_loan = pill_button(bar_inner, "وام/مساعده جدید", command=lambda: self._show_loan_dialog())
        self.btn_new_loan.pack(side="left", padx=4)
        self.btn_edit_loan = icon_button(
            bar_inner, "edit",
            text="ویرایش",
            font=fa(9, "bold"), bg="#f59e0b", fg="#ffffff",
            bd=0, relief="flat", cursor="hand2", padx=10, pady=4,
            command=self._edit_selected_loan, size=(22, 22),
        )
        self.btn_edit_loan.pack(side="left", padx=4)

        self.btn_pay_installment = icon_button(
            bar_inner, "approve",
            text="تسویه قسط",
            font=fa(9, "bold"), bg="#10b981", fg="#ffffff",
            bd=0, relief="flat", cursor="hand2", padx=10, pady=4,
            command=self._pay_selected_installment, size=(22, 22),
        )
        self.btn_pay_installment.pack(side="left", padx=4)

        self.btn_settle_loan = icon_button(
            bar_inner, "approve",
            text="تسویه کامل وام",
            font=fa(9, "bold"), bg="#6366f1", fg="#ffffff",
            bd=0, relief="flat", cursor="hand2", padx=10, pady=4,
            command=self._settle_selected_loan, size=(22, 22),
        )
        self.btn_settle_loan.pack(side="left", padx=4)

        self.btn_cancel_loan = icon_button(
            bar_inner, "delete",
            text="لغو وام",
            font=fa(9, "bold"), bg=p["danger"], fg="#ffffff",
            bd=0, relief="flat", cursor="hand2", padx=10, pady=4,
            command=self._cancel_selected_loan, size=(22, 22),
        )
        self.btn_cancel_loan.pack(side="left", padx=4)

        loans_card = SurfaceCard(self.loans_frame, p, title="وام‌ها و مساعده‌ها", subtitle="مانده بدهی و سررسید بعدی هر وام")
        loans_card.pack(fill="both", expand=True)

        cols = ("id", "employee", "loan_type", "title", "principal", "installment_count", "outstanding", "next_due_date", "status")
        self.loans_tree = ttk.Treeview(loans_card, columns=cols, show="headings", height=8)
        headings = {
            "id": "شناسه", "employee": "پرسنل", "loan_type": "نوع",
            "title": "عنوان", "principal": "مبلغ", "installment_count": "تعداد اقساط",
            "outstanding": "مانده", "next_due_date": "سررسید بعدی", "status": "وضعیت",
        }
        for c, h in headings.items():
            self.loans_tree.heading(c, text=h)
            self.loans_tree.column(c, width=105, anchor="center")
        scroll_y = ttk.Scrollbar(loans_card, orient="vertical", command=self.loans_tree.yview)
        self.loans_tree.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side="left", fill="y")
        self.loans_tree.pack(fill="both", expand=True, padx=8, pady=8)
        self.loans_tree.bind("<<TreeviewSelect>>", lambda _: self._refresh_loan_installments())

        inst_card = SurfaceCard(self.loans_frame, p, title="اقساط وام انتخاب‌شده", subtitle="برای تسویه دستی، قسط را انتخاب و «تسویه قسط» را بزنید")
        inst_card.pack(fill="both", expand=True, pady=(10, 0))

        icols = ("installment_no", "due_date", "amount", "paid_amount", "remaining", "status", "paid_at", "payment_ref")
        self.inst_tree = ttk.Treeview(inst_card, columns=icols, show="headings", height=8)
        iheading = {
            "installment_no": "قسط", "due_date": "سررسید", "amount": "مبلغ قسط",
            "paid_amount": "پرداخت‌شده", "remaining": "مانده", "status": "وضعیت",
            "paid_at": "تاریخ پرداخت", "payment_ref": "شماره پیگیری",
        }
        for c, h in iheading.items():
            self.inst_tree.heading(c, text=h)
            self.inst_tree.column(c, width=105, anchor="center")
        iscroll = ttk.Scrollbar(inst_card, orient="vertical", command=self.inst_tree.yview)
        self.inst_tree.configure(yscrollcommand=iscroll.set)
        iscroll.pack(side="left", fill="y")
        self.inst_tree.pack(fill="both", expand=True, padx=8, pady=8)

        self._loans_map = {}
        self._inst_map = {}
        self._selected_loan_id = None

    def _edit_selected_loan(self):
        loan = self._selected_loan()
        if loan:
            self._show_loan_dialog(loan)

    def _pay_selected_installment(self):
        sel = self.inst_tree.selection()
        if not sel:
            messagebox.showwarning("هشدار", "یک قسط را از جدول اقساط انتخاب کنید.")
            return
        installment_id = self._inst_map.get(sel[0])
        loan = self._selected_loan()
        try:
            amount = simpledialog.askfloat(
                "تسویه قسط",
                f"مبلغ پرداخت (خالی = کل مانده):\nوام: {loan['title'] if loan else ''}",
                parent=self,
            )
            pr.record_loan_payment(
                installment_id, amount=amount, user=self.current_user)
            self._refresh_loans()
            messagebox.showinfo("موفقیت", "پرداخت قسط ثبت شد.")
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))

    def _settle_selected_loan(self):
        loan = self._selected_loan()
        if not loan:
            return
        if not messagebox.askyesno(
                "تأیید", f"تسویه کامل وام «{loan.get('title')}» انجام شود؟",
                parent=self):
            return
        try:
            pr.settle_loan(loan["id"], user=self.current_user)
            self._refresh_loans()
            messagebox.showinfo("موفقیت", "وام تسویه شد.")
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))

    def _cancel_selected_loan(self):
        loan = self._selected_loan()
        if not loan:
            return
        if not messagebox.askyesno(
                "تأیید", f"وام «{loan.get('title')}» لغو شود؟",
                parent=self):
            return
        try:
            pr.cancel_loan(loan["id"], user=self.current_user)
            self._refresh_loans()
            messagebox.showinfo("موفقیت", "وام لغو شد.")
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))

    def _refresh_loans(self):
        employees = pr.list_employees(user=self.current_user)
        labels = ["همه پرسنل"] + [
            f"{e['full_name']} ({e['personnel_code']})" for e in employees
        ]
        self.loan_emp_combo["values"] = labels
        if self.loan_emp_var.get() not in labels:
            self.loan_emp_var.set("همه پرسنل")

        status_map = {"همه": "all", "فعال": "active", "تسویه‌شده": "completed", "لغوشده": "cancelled"}
        emp_id = None
        if self.loan_emp_var.get() != "همه پرسنل":
            emp = next(
                (e for e in employees
                 if f"{e['full_name']} ({e['personnel_code']})" == self.loan_emp_var.get()),
                None,
            )
            emp_id = emp["id"] if emp else None

        loans = pr.list_loans(
            employee_id=emp_id,
            status=status_map.get(self.loan_status_var.get(), "all"),
            user=self.current_user,
        )
        for item in self.loans_tree.get_children():
            self.loans_tree.delete(item)
        self._loans_map = {}
        for loan in loans:
            iid = str(loan["id"])
            self._loans_map[iid] = loan["id"]
            self.loans_tree.insert("", "end", iid=iid, values=(
                loan["id"],
                f"{loan.get('full_name') or ''} ({loan.get('personnel_code') or ''})",
                loan.get("loan_type_label") or loan.get("loan_type"),
                loan.get("title"),
                money_text(loan.get('principal') or 0),
                loan.get("installment_count"),
                money_text(loan.get('outstanding') or 0),
                loan.get("next_due_date") or "—",
                self._LOAN_STATUS_LABELS.get(loan.get("status"), loan.get("status")),
            ))
        if self.loans_tree.get_children():
            first = self.loans_tree.get_children()[0]
            self.loans_tree.selection_set(first)
            self._selected_loan_id = self._loans_map.get(first)
            self._refresh_loan_installments()
        else:
            self._selected_loan_id = None
            self._refresh_loan_installments()

    def _selected_loan(self):
        sel = self.loans_tree.selection()
        if not sel:
            messagebox.showwarning("هشدار", "یک وام را از جدول انتخاب کنید.")
            return None
        return pr.get_loan(self._loans_map.get(sel[0]), user=self.current_user)

    def _refresh_loan_installments(self):
        for item in self.inst_tree.get_children():
            self.inst_tree.delete(item)
        self._inst_map = {}
        sel = self.loans_tree.selection()
        if not sel:
            return
        loan_id = self._loans_map.get(sel[0])
        self._selected_loan_id = loan_id
        loan = pr.get_loan(loan_id, user=self.current_user)
        if not loan:
            return
        for inst in loan.get("installments", []):
            iid = str(inst["id"])
            self._inst_map[iid] = inst["id"]
            self.inst_tree.insert("", "end", iid=iid, values=(
                inst["installment_no"],
                inst.get("due_date") or "—",
                money_text(inst.get('amount') or 0),
                money_text(inst.get('paid_amount') or 0),
                money_text(inst.get('remaining') or 0),
                self._INSTALLMENT_STATUS_LABELS.get(inst.get("status"), inst.get("status")),
                (inst.get("paid_at") or "—")[:10],
                inst.get("payment_ref") or "—",
            ))

    def _show_loan_dialog(self, loan=None):
        d = tk.Toplevel(self)
        d.title("ویرایش وام/مساعده" if loan else "ثبت وام/مساعده جدید")
        d.geometry("480x520")
        d.grab_set()
        p = self.palette
        d.config(bg=p["bg"])

        employees = pr.list_employees(status="active", user=self.current_user)
        emp_labels = [f"{e['full_name']} ({e['personnel_code']})" for e in employees]
        emp_map = {f"{e['full_name']} ({e['personnel_code']})": e["id"] for e in employees}

        f_emp = tk.Frame(d, bg=p["bg"])
        f_emp.pack(fill="x", padx=15, pady=6)
        tk.Label(f_emp, text="پرسنل:", font=fa(9, "bold"), bg=p["bg"], fg=p["text"], width=18, anchor="e").pack(side="right")
        v_emp = tk.StringVar()
        if loan:
            v_emp.set(f"{loan.get('full_name')} ({loan.get('personnel_code')})")
        elif emp_labels:
            v_emp.set(emp_labels[0])
        cb_emp = ttk.Combobox(f_emp, textvariable=v_emp, values=emp_labels, state="readonly", font=fa(9), width=26)
        cb_emp.pack(side="right", padx=6)
        if loan:
            cb_emp.configure(state="disabled")

        fields = [
            ("loan_type", "نوع (loan=وام / advance=مساعده):",
             loan.get("loan_type") if loan else "loan"),
            ("title", "عنوان:", loan.get("title", "") if loan else ""),
            ("principal", "مبلغ کل (تومان):",
             str(int(round(loan.get("principal") or 0))) if loan else "0"),
            ("installment_count", "تعداد اقساط:",
             str(loan.get("installment_count") or 1) if loan else "1"),
            ("first_due_date", "سررسید اولین قسط (YYYY-MM-DD):",
             loan.get("first_due_date") or "" if loan else ""),
            ("notes", "توضیحات:", loan.get("notes") or "" if loan else ""),
        ]
        vars_map = {}
        for key, lbl, init in fields:
            f = tk.Frame(d, bg=p["bg"])
            f.pack(fill="x", padx=15, pady=4)
            tk.Label(f, text=lbl, font=fa(9, "bold"), bg=p["bg"], fg=p["text"], width=30, anchor="e").pack(side="right")
            v = tk.StringVar(value=str(init))
            tk.Entry(f, textvariable=v, font=fa(9), width=24).pack(side="right", padx=6)
            vars_map[key] = v

        if loan:
            tk.Label(
                d, text="تغییر مبلغ/تعداد اقساط فقط تا قبل از اولین تسویه مجاز است.",
                font=fa(8), bg=p["bg"], fg=p["muted"],
            ).pack(anchor="e", padx=15)

        def _save():
            try:
                data = {k: v.get().strip() for k, v in vars_map.items()}
                data["principal"] = float(data["principal"] or 0)
                data["installment_count"] = int(float(data["installment_count"] or 1))
                if loan:
                    pr.update_loan(loan["id"], data, user=self.current_user)
                else:
                    data["employee_id"] = emp_map.get(v_emp.get())
                    if not data["employee_id"]:
                        raise ValueError("پرسنل معتبر انتخاب نشده است.")
                    pr.create_loan(data, user=self.current_user)
                d.destroy()
                self._refresh_loans()
                messagebox.showinfo("موفقیت", "وام/مساعده با موفقیت ثبت شد.")
            except Exception as exc:
                messagebox.showerror("خطا", str(exc))

        pill_button(d, "ذخیره", command=_save).pack(pady=15)

    # ====================================================
    # ۵) زیرتب گزارش‌ها
    # ====================================================
    def _build_reports_view(self):
        p = self.palette
        self.reports_frame = tk.Frame(self.content_container, bg=p["bg"])
        card = SurfaceCard(self.reports_frame, p, title="گزارش‌های حقوق و دستمزد", subtitle="خلاصه مدیریتی و سوابق پرداخت")
        card.pack(fill="both", expand=True)
        bar = tk.Frame(card, bg=p["card"], padx=10, pady=8)
        bar.pack(fill="x")
        icon_button(bar, "refresh", text="بارگذاری گزارش", font=fa(9, "bold"), bg=p["accent"], fg="#ffffff", bd=0, relief="flat", padx=10, pady=4, command=self._refresh_reports, size=(22, 22)).pack(side="left", padx=4)
        icon_button(bar, "view", text="تاریخچه پرداخت", font=fa(9, "bold"), bg="#6366f1", fg="#ffffff", bd=0, relief="flat", padx=10, pady=4, command=self._show_payment_history, size=(22, 22)).pack(side="left", padx=4)

        self.report_text = tk.Text(card, font=fa(9), bg=p["card"], fg=p["text"], relief="flat", padx=12, pady=12, state="normal")
        self.report_text.pack(fill="both", expand=True, padx=8, pady=8)

    def _refresh_reports(self):
        summary = pr.payroll_summary(user=self.current_user)
        payments = pr.list_payment_records(user=self.current_user)
        lines = [
            "گزارش مدیریتی حقوق و دستمزد",
            "-" * 40,
            f"تعداد دوره‌ها: {summary.get('runs', 0)}",
            f"پرسنل فعال: {summary.get('active_employees', 0)}",
            f"جمع ناخالص: {money_text(summary.get('gross', 0))}",
            f"جمع خالص: {money_text(summary.get('net', 0))}",
            f"مالیات کل: {money_text(summary.get('tax', 0))}",
            f"بیمه کارمند: {money_text(summary.get('employee_insurance', 0))}",
            f"بیمه کارفرما: {money_text(summary.get('employer_insurance', 0))}",
            "-" * 40,
            "سوابق پرداخت:",
        ]
        for payment in payments[:20]:
            lines.append(f"{payment['period_name']} | {payment['year']}/{payment['month']} | {payment['status']} | خالص {money_text(payment.get('total_net', 0))}")
        self.report_text.delete("1.0", tk.END)
        self.report_text.insert(tk.END, "\n".join(lines))

    def _show_payment_history(self):
        payments = pr.list_payment_records(user=self.current_user)
        text = "\n".join(f"{p['period_name']} | {p['year']}/{p['month']} | {p['status']} | {p.get('paid_at') or p.get('approved_at') or '-'}" for p in payments) or "سابقه پرداختی ثبت نشده است."
        messagebox.showinfo("سوابق پرداخت", text)

    # ====================================================
    # ۶) زیرتب تنظیمات مالیات و بیمه
    # ====================================================
    def _build_config_view(self):
        p = self.palette
        self.settings_frame = tk.Frame(self.content_container, bg=p["bg"])

        card = SurfaceCard(self.settings_frame, p, title="تنظیمات مالیات، بیمه و مبالغ پایه", subtitle="تمام مقادیر توسط مدیر قابل تعریف و غیرفعال‌سازی هستند")
        card.pack(fill="both", expand=True, padx=4, pady=4)

        form = tk.Frame(card, bg=p["card"], padx=15, pady=15)
        form.pack(fill="both", expand=True)

        # سطر ۱: کشور و سال
        r1 = tk.Frame(form, bg=p["card"])
        r1.pack(fill="x", pady=6)

        tk.Label(r1, text="کشور قانونی:", font=fa(9, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=6)
        self.cfg_country_var = tk.StringVar(value="IR")
        tk.Entry(r1, textvariable=self.cfg_country_var, font=fa(9), width=10, justify="center").pack(side="right", padx=6)

        tk.Label(r1, text="سال مالی/قانون:", font=fa(9, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=6)
        self.cfg_year_var = tk.StringVar(value="1403")
        tk.Entry(r1, textvariable=self.cfg_year_var, font=fa(9), width=10, justify="center").pack(side="right", padx=6)

        tk.Button(r1, text="🔄 بارگذاری قوانین این سال", font=fa(9), bg=p["bg"], fg=p["text"], command=self._load_config_for_year).pack(side="right", padx=10)

        # سطر ۲: معافیت و نرخ‌های بیمه
        r2 = tk.Frame(form, bg=p["card"])
        r2.pack(fill="x", pady=6)

        tk.Label(r2, text="معافیت مالیات ماهانه (تومان):", font=fa(9, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=6)
        self.cfg_exemption_var = tk.StringVar(value="0")
        tk.Entry(r2, textvariable=self.cfg_exemption_var, font=fa(9), width=18, justify="center").pack(side="right", padx=6)

        tk.Label(r2, text="نرخ بیمه سهم کارمند (%):", font=fa(9, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=6)
        self.cfg_emp_ins_var = tk.StringVar(value="0")
        tk.Entry(r2, textvariable=self.cfg_emp_ins_var, font=fa(9), width=8, justify="center").pack(side="right", padx=6)

        tk.Label(r2, text="نرخ بیمه سهم کارفرما (%):", font=fa(9, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=6)
        self.cfg_empr_ins_var = tk.StringVar(value="0")
        tk.Entry(r2, textvariable=self.cfg_empr_ins_var, font=fa(9), width=8, justify="center").pack(side="right", padx=6)

        # سطر ۳: ضریب اضافه‌کار و موظفی
        r3 = tk.Frame(form, bg=p["card"])
        r3.pack(fill="x", pady=6)

        tk.Label(r3, text="ضریب اضافه‌کاری:", font=fa(9, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=6)
        self.cfg_overtime_rate_var = tk.StringVar(value="1.4")
        tk.Entry(r3, textvariable=self.cfg_overtime_rate_var, font=fa(9), width=8, justify="center").pack(side="right", padx=6)

        tk.Label(r3, text="ساعات کار موظف ماهانه:", font=fa(9, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=6)
        self.cfg_work_hours_var = tk.StringVar(value="176")
        tk.Entry(r3, textvariable=self.cfg_work_hours_var, font=fa(9), width=8, justify="center").pack(side="right", padx=6)

        # سطر ۴: مزایای پیش‌فرض
        r4 = tk.Frame(form, bg=p["card"])
        r4.pack(fill="x", pady=6)

        tk.Label(r4, text="حق مسکن پیش‌فرض (تومان):", font=fa(9, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=6)
        self.cfg_housing_var = tk.StringVar(value="0")
        tk.Entry(r4, textvariable=self.cfg_housing_var, font=fa(9), width=14, justify="center").pack(side="right", padx=6)

        tk.Label(r4, text="بن کارگری پیش‌فرض (تومان):", font=fa(9, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=6)
        self.cfg_food_var = tk.StringVar(value="0")
        tk.Entry(r4, textvariable=self.cfg_food_var, font=fa(9), width=14, justify="center").pack(side="right", padx=6)

        tk.Label(r4, text="حق اولاد هر فرزند (تومان):", font=fa(9, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=6)
        self.cfg_child_var = tk.StringVar(value="0")
        tk.Entry(r4, textvariable=self.cfg_child_var, font=fa(9), width=14, justify="center").pack(side="right", padx=6)

        # پله‌های مالیاتی JSON
        tk.Label(form, text="پله‌های مالیاتی (جدول JSON):", font=fa(9, "bold"), bg=p["card"], fg=p["text"], anchor="e").pack(fill="x", pady=(10, 4))
        self.cfg_brackets_text = tk.Text(form, font=mono(9), height=7, bg=p["bg"], fg=p["text"])
        self.cfg_brackets_text.pack(fill="x", pady=(0, 10))

        self.btn_save_cfg = pill_button(form, "ذخیره تنظیمات مالیات و بیمه", command=self._save_config_from_view)
        self.btn_save_cfg.pack(anchor="e", pady=6)

    # ====================================================
    # مدیریت سوئیچ بین زیرتب‌ها
    # ====================================================
    def _switch_sub_tab(self, tab_key):
        self.current_tab = tab_key
        frames = (
            self.runs_frame,
            self.employees_frame,
            self.attendance_frame,
            self.loans_frame,
            self.rules_frame,
            self.reports_frame,
            self.settings_frame,
        )
        for frame in frames:
            frame.pack_forget()

        if tab_key == "runs":
            self.runs_frame.pack(fill="both", expand=True)
            self._refresh_runs()
        elif tab_key == "employees":
            self.employees_frame.pack(fill="both", expand=True)
            self._refresh_employees()
        elif tab_key == "attendance":
            self.attendance_frame.pack(fill="both", expand=True)
            self._refresh_attendance()
        elif tab_key == "loans":
            self.loans_frame.pack(fill="both", expand=True)
            self._refresh_loans()
        elif tab_key == "rules":
            self.rules_frame.pack(fill="both", expand=True)
            self._refresh_rules()
        elif tab_key == "reports":
            self.reports_frame.pack(fill="both", expand=True)
            self._refresh_reports()
        elif tab_key in {"settings", "config"}:
            self.settings_frame.pack(fill="both", expand=True)
            self._load_config_for_year()

    # ====================================================
    # داده‌ها و به‌روزرسانی
    # ====================================================
    def _refresh(self):
        self._refresh_kpis()
        if self.current_tab == "runs":
            self._refresh_runs()
        elif self.current_tab == "employees":
            self._refresh_employees()
        elif self.current_tab == "attendance":
            self._refresh_attendance()
        elif self.current_tab == "loans":
            self._refresh_loans()
        elif self.current_tab == "rules":
            self._refresh_rules()
        elif self.current_tab == "reports":
            self._refresh_reports()

    def _refresh_kpis(self):
        runs = pr.list_payroll_runs(user=self.current_user)
        employees = pr.list_employees(status="active", user=self.current_user)

        total_net = sum(r.get("total_net", 0) for r in runs)
        total_tax = sum(r.get("total_tax", 0) for r in runs)
        total_ins = sum(r.get("total_insurance_employee", 0) + r.get("total_insurance_employer", 0) for r in runs)

        self._kpi_cards["total_net"].set_value(money_text(total_net), caption="جمع خالص همه دوره‌ها")
        self._kpi_cards["total_tax"].set_value(money_text(total_tax), caption="مالیات پرداختی کل")
        self._kpi_cards["total_ins"].set_value(money_text(total_ins), caption="سهم کارمند و کارفرما")
        self._kpi_cards["emp_count"].set_value(str(len(employees)), caption="پرسنل فعال")

    def _refresh_runs(self):
        runs = pr.list_payroll_runs(user=self.current_user)
        values = []
        self._runs_map = {}

        for r in runs:
            lbl = f"{r['period_name']} (سال {r['year']} - ماه {r['month']}) [{r['status']}]"
            values.append(lbl)
            self._runs_map[lbl] = r["id"]

        self.run_combo["values"] = values
        if values:
            if not self.run_combo_var.get() or self.run_combo_var.get() not in self._runs_map:
                self.run_combo_var.set(values[0])
                self.selected_run_id = self._runs_map[values[0]]
            else:
                self.selected_run_id = self._runs_map[self.run_combo_var.get()]
            self._refresh_slips_table()
        else:
            self.run_combo_var.set("")
            self.selected_run_id = None
            for item in self.slips_tree.get_children():
                self.slips_tree.delete(item)

    def _on_run_selected(self, event=None):
        lbl = self.run_combo_var.get()
        if lbl in self._runs_map:
            self.selected_run_id = self._runs_map[lbl]
            self._refresh_slips_table()

    def _refresh_slips_table(self):
        for item in self.slips_tree.get_children():
            self.slips_tree.delete(item)

        if not self.selected_run_id:
            return

        slips = pr.list_slips_for_run(self.selected_run_id, user=self.current_user)
        for s in slips:
            self.slips_tree.insert(
                "", "end", iid=str(s["id"]),
                values=(
                    s["personnel_code"],
                    s["full_name"],
                    money_text(s['base_salary']),
                    s["worked_days"],
                    s["overtime_hours"],
                    money_text(s['gross_salary']),
                    money_text(s['employee_insurance']),
                    money_text(s['tax_amount']),
                    money_text(s['total_deductions']),
                    money_text(s['net_salary']),
                    s.get("status", "پیش‌نویس"),
                ),
            )

    def _refresh_employees(self):
        for item in self.emp_tree.get_children():
            self.emp_tree.delete(item)

        search = self.emp_search_var.get().strip() if hasattr(self, "emp_search_var") else ""
        employees = pr.list_employees(search=search, user=self.current_user)

        for e in employees:
            self.emp_tree.insert(
                "", "end", iid=str(e["id"]),
                values=(
                    e["id"],
                    e["personnel_code"],
                    e["full_name"],
                    e.get("job_title", "—"),
                    e.get("department", "—"),
                    money_text(e.get('base_salary', 0)),
                    e.get("phone", "—") or "—",
                    "فعال" if e.get("status") == "active" else "غیرفعال",
                ),
            )

    def _can(self, permission):
        checker = getattr(self.app, "has_permission", None)
        if callable(checker):
            try:
                return bool(checker(permission))
            except Exception:
                return False
        # fallback برای تست‌های UI قدیمی که فقط current_user دارند
        try:
            from electrocalc.auth import permissions as perm_module
            return bool(perm_module.has_any_permission(self.current_user, [permission]))
        except Exception:
            return False

    def _apply_permission_visibility(self):
        """پنهان‌کردن عملیات UI بدون مجوز؛ سرویس همچنان مرجع نهایی است."""
        mapping = {
            getattr(self, "btn_new_run", None): self._can("payroll.create") or self._can("payroll.calculate"),
            getattr(self, "btn_new_emp", None): self._can("payroll.employees.manage"),
            getattr(self, "btn_calc_slip", None): self._can("payroll.edit") or self._can("payroll.calculate"),
            getattr(self, "btn_approve_run", None): self._can("payroll.approve"),
            getattr(self, "btn_mark_paid", None): self._can("payroll.pay"),
            getattr(self, "btn_del_run", None): self._can("payroll.delete"),
            getattr(self, "btn_edit_emp", None): self._can("payroll.employees.manage"),
            getattr(self, "btn_del_emp", None): self._can("payroll.employees.manage"),
            getattr(self, "btn_salary_history", None): self._can("payroll.view") or self._can("payroll.employees.manage"),
            getattr(self, "btn_save_attendance", None): self._can("payroll.attendance.manage"),
            getattr(self, "btn_shift", None): self._can("payroll.attendance.manage"),
            getattr(self, "btn_new_loan", None): self._can("payroll.loans.manage"),
            getattr(self, "btn_edit_loan", None): self._can("payroll.loans.manage"),
            getattr(self, "btn_pay_installment", None): self._can("payroll.loans.manage"),
            getattr(self, "btn_settle_loan", None): self._can("payroll.loans.manage"),
            getattr(self, "btn_cancel_loan", None): self._can("payroll.loans.manage"),
            getattr(self, "btn_new_rule", None): self._can("payroll.rules.manage"),
            getattr(self, "btn_edit_rule", None): self._can("payroll.rules.manage"),
            getattr(self, "btn_delete_rule", None): self._can("payroll.rules.manage"),
            getattr(self, "btn_save_cfg", None): self._can("payroll.settings"),
        }
        for button, allowed in mapping.items():
            if button is None:
                continue
            if not allowed:
                try:
                    button.pack_forget()
                except Exception:
                    pass

    def _load_config_for_year(self):
        try:
            c = self.cfg_country_var.get().strip().upper()
            y = int(self.cfg_year_var.get().strip())
        except Exception:
            c, y = "IR", 1403

        try:
            cfg = pr.get_payroll_config(c, y, user=self.current_user)
        except ValueError:
            # هیچ نرخ قانونی‌ای از پیش فرض نمی‌شود؛ مدیر باید آن را ثبت کند.
            cfg = {}

        self.cfg_exemption_var.set(str(int(cfg.get("tax_exemption_monthly", 0))))
        self.cfg_emp_ins_var.set(str(float(cfg.get("employee_insurance_rate", 0)) * 100))
        self.cfg_empr_ins_var.set(str(float(cfg.get("employer_insurance_rate", 0)) * 100))
        self.cfg_overtime_rate_var.set(str(cfg.get("overtime_rate", 1.4)))
        self.cfg_work_hours_var.set(str(cfg.get("work_hours_monthly", 176)))
        self.cfg_housing_var.set(str(int(cfg.get("housing_allowance_default", 0))))
        self.cfg_food_var.set(str(int(cfg.get("food_allowance_default", 0))))
        self.cfg_child_var.set(str(int(cfg.get("child_allowance_per_child", 0))))

        self.cfg_brackets_text.delete("1.0", tk.END)
        brackets = cfg.get("tax_brackets", pr.DEFAULT_TAX_BRACKETS_IR1403)
        self.cfg_brackets_text.insert(tk.END, json.dumps(brackets, ensure_ascii=False, indent=2))

    def _save_config_from_view(self):
        try:
            c = self.cfg_country_var.get().strip().upper()
            y = int(self.cfg_year_var.get().strip())
            exemption = float(self.cfg_exemption_var.get().strip())  # تومان
            emp_ins = float(self.cfg_emp_ins_var.get().strip()) / 100.0
            empr_ins = float(self.cfg_empr_ins_var.get().strip()) / 100.0
            ov_rate = float(self.cfg_overtime_rate_var.get().strip())
            w_hours = float(self.cfg_work_hours_var.get().strip())
            housing = float(self.cfg_housing_var.get().strip() or 0)
            food = float(self.cfg_food_var.get().strip() or 0)
            child = float(self.cfg_child_var.get().strip() or 0)

            raw_brackets = self.cfg_brackets_text.get("1.0", tk.END).strip()
            tax_brackets = json.loads(raw_brackets)

            data = {
                "country": c,
                "year": y,
                "title": f"قوانین حقوق {c} سال {y}",
                "tax_exemption_monthly": exemption,
                "employee_insurance_rate": emp_ins,
                "employer_insurance_rate": empr_ins,
                "overtime_rate": ov_rate,
                "work_hours_monthly": w_hours,
                "housing_allowance_default": housing,
                "food_allowance_default": food,
                "child_allowance_per_child": child,
                "tax_brackets": tax_brackets,
            }
            pr.save_payroll_config(data, user=self.current_user)
            messagebox.showinfo("موفقیت", "تنظیمات مالیات و بیمه با موفقیت ذخیره شد.")
        except Exception as err:
            messagebox.showerror("خطا", f"خطا در ثبت تنظیمات: {err}")

    # ====================================================
    # دیالوگ‌ها و عملیات پرسنل و حقوق
    # ====================================================
    def _show_new_run_dialog(self):
        d = tk.Toplevel(self)
        d.title("ایجاد دوره حقوق جدید")
        d.geometry("380x300")
        d.grab_set()

        p = self.palette
        d.config(bg=p["bg"])

        tk.Label(d, text="عنوان دوره (مثلاً فروردین ۱۴۰۳):", font=fa(9, "bold"), bg=p["bg"], fg=p["text"]).pack(anchor="e", padx=15, pady=(15, 2))
        v_title = tk.StringVar(value="حقوق فروردین ۱۴۰۳")
        tk.Entry(d, textvariable=v_title, font=fa(9), width=30).pack(padx=15, pady=2)

        tk.Label(d, text="سال:", font=fa(9, "bold"), bg=p["bg"], fg=p["text"]).pack(anchor="e", padx=15, pady=(8, 2))
        v_year = tk.StringVar(value="1403")
        tk.Entry(d, textvariable=v_year, font=fa(9), width=15).pack(padx=15, pady=2)

        tk.Label(d, text="ماه (۱ تا ۱۲):", font=fa(9, "bold"), bg=p["bg"], fg=p["text"]).pack(anchor="e", padx=15, pady=(8, 2))
        v_month = tk.StringVar(value="1")
        tk.Entry(d, textvariable=v_month, font=fa(9), width=15).pack(padx=15, pady=2)

        def _save():
            try:
                run = pr.create_payroll_run(
                    period_name=v_title.get().strip(),
                    year=int(v_year.get().strip()),
                    month=int(v_month.get().strip()),
                    created_by=self.current_user.get("username", "admin"),
                    user=self.current_user,
                )
                d.destroy()
                self._refresh()
                messagebox.showinfo("موفقیت", f"دوره حقوق «{run['period_name']}» ایجاد شد.")
            except Exception as e:
                messagebox.showerror("خطا", str(e))

        pill_button(d, "ایجاد دوره", command=_save).pack(pady=20)

    def _show_new_employee_dialog(self):
        self._show_employee_form_dialog()

    def _edit_selected_employee(self):
        sel = self.emp_tree.selection()
        if not sel:
            messagebox.showwarning("هشدار", "لطفاً ابتدا یک پرسنل را از جدول انتخاب کنید.")
            return
        emp_id = int(sel[0])
        emp = pr.get_employee(emp_id, user=self.current_user)
        if emp:
            self._show_employee_form_dialog(emp)

    def _delete_selected_employee(self):
        sel = self.emp_tree.selection()
        if not sel:
            messagebox.showwarning("هشدار", "لطفاً ابتدا یک پرسنل را از جدول انتخاب کنید.")
            return
        emp_id = int(sel[0])
        if messagebox.askyesno("تأیید حذف", "آیا از حذف این پرونده پرسنلی اطمینان دارید؟"):
            pr.delete_employee(emp_id, user=self.current_user)
            self._refresh_employees()

    def _show_salary_history_dialog(self):
        sel = self.emp_tree.selection()
        if not sel:
            messagebox.showwarning("هشدار", "لطفاً ابتدا یک پرسنل را از جدول انتخاب کنید.")
            return
        emp_id = int(sel[0])
        emp = pr.get_employee(emp_id, user=self.current_user)
        if not emp:
            messagebox.showerror("خطا", "پرسنل یافت نشد.")
            return

        d = tk.Toplevel(self)
        d.title(f"سوابق حقوق - {emp['full_name']}")
        d.geometry("760x520")
        p = self.palette
        d.config(bg=p["bg"])

        top = tk.Frame(d, bg=p["card"], padx=10, pady=8)
        top.pack(fill="x", padx=12, pady=(12, 6))
        tk.Label(top, text=f"حقوق پایه فعلی: {money_text(emp.get('base_salary', 0))}", font=fa(10, "semibold"), bg=p["card"], fg=p["text"]).pack(side="right")

        cols = ("effective_date", "base_salary", "daily_rate", "hourly_rate", "change_reason", "created_at")
        tree = ttk.Treeview(d, columns=cols, show="headings", height=10)
        headings = {
            "effective_date": "تاریخ اعتبار", "base_salary": "حقوق پایه", "daily_rate": "دستمزد روزانه",
            "hourly_rate": "دستمزد ساعتی", "change_reason": "دلیل تغییر", "created_at": "ثبت",
        }
        for c, h in headings.items():
            tree.heading(c, text=h)
            tree.column(c, width=105, anchor="center")
        sb = ttk.Scrollbar(d, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        sb.pack(side="left", fill="y", padx=(12, 0), pady=6)
        tree.pack(fill="both", expand=True, padx=(0 if sb else 12), pady=6)

        def _refresh_history():
            for item in tree.get_children():
                tree.delete(item)
            for row in pr.get_employee_salary_history(emp_id, user=self.current_user):
                tree.insert("", "end", values=(
                    row.get("effective_date"), money_text(row.get("base_salary") or 0),
                    money_text(row.get("daily_rate") or 0), money_text(row.get("hourly_rate") or 0),
                    row.get("change_reason") or "—", (row.get("created_at") or "")[:19],
                ))
        _refresh_history()

        if not self._can("payroll.employees.manage"):
            return

        form = tk.LabelFrame(d, text="ثبت تغییر حقوق", font=fa(9, "bold"), bg=p["bg"], fg=p["text"])
        form.pack(fill="x", padx=12, pady=(0, 12))
        vars_map = {}
        fields = [
            ("effective_date", "تاریخ اعتبار YYYY-MM-DD:", __import__("datetime").date.today().isoformat()),
            ("base_salary", "حقوق پایه جدید (تومان):", str(int(emp.get("base_salary", 0)))),
            ("daily_rate", "دستمزد روزانه (تومان):", str(int(emp.get("daily_rate", 0) or 0))),
            ("hourly_rate", "دستمزد ساعتی (تومان):", str(int(emp.get("hourly_rate", 0) or 0))),
            ("change_reason", "دلیل تغییر:", ""),
        ]
        for idx, (key, label, init) in enumerate(fields):
            f = tk.Frame(form, bg=p["bg"])
            f.grid(row=idx // 2, column=idx % 2, sticky="ew", padx=8, pady=5)
            form.columnconfigure(idx % 2, weight=1)
            tk.Label(f, text=label, font=fa(8, "semibold"), bg=p["bg"], fg=p["muted"], anchor="e").pack(fill="x")
            v = tk.StringVar(value=init)
            tk.Entry(f, textvariable=v, font=fa(9)).pack(fill="x", pady=(2, 0))
            vars_map[key] = v

        def _save_history():
            try:
                data = {k: v.get().strip() for k, v in vars_map.items()}
                for numeric in ("base_salary", "daily_rate", "hourly_rate"):
                    data[numeric] = float(data[numeric] or 0)
                pr.record_employee_salary_change(emp_id, data, user=self.current_user)
                _refresh_history()
                messagebox.showinfo("موفقیت", "تغییر حقوق با تاریخ اعتبار ثبت شد.")
            except Exception as exc:
                messagebox.showerror("خطا", str(exc))
        pill_button(form, "ثبت سابقه", command=_save_history).grid(row=2, column=0, columnspan=2, pady=8)

    def _show_employee_form_dialog(self, emp=None):
        d = tk.Toplevel(self)
        d.title("ویرایش پرسنل" if emp else "تعریف پرسنل جدید")
        d.geometry("480x760")
        d.grab_set()

        p = self.palette
        d.config(bg=p["bg"])

        fields = [
            ("personnel_code", "کد پرسنلی (اجباری):", emp["personnel_code"] if emp else ""),
            ("full_name", "نام و خانوادگی (اجباری):", emp["full_name"] if emp else ""),
            ("national_id", "کد ملی:", emp.get("national_id", "") if emp else ""),
            ("job_title", "سمت شغلی:", emp.get("job_title", "کارشناس") if emp else "کارشناس"),
            ("department", "واحد / بخش:", emp.get("department", "فنی") if emp else "فنی"),
            ("employment_type", "نوع همکاری (full_time/contract/part_time):",
             emp.get("employment_type", "full_time") if emp else "full_time"),
            ("base_salary", "حقوق پایه ماهانه (تومان):", str(int(emp.get("base_salary", 0))) if emp else "0"),
            ("daily_rate", "دستمزد روزانه (تومان):", str(int(emp.get("daily_rate", 0) or 0)) if emp else "0"),
            ("hourly_rate", "دستمزد ساعتی (تومان):", str(int(emp.get("hourly_rate", 0) or 0)) if emp else "0"),
            ("phone", "شماره تماس:", emp.get("phone", "") if emp else ""),
            ("bank_name", "نام بانک:", emp.get("bank_name", "ملی") if emp else "ملی"),
            ("bank_account", "شماره حساب/کارت:", emp.get("bank_account", "") if emp else ""),
            ("iban", "شبا (IBAN):", emp.get("iban", "") if emp else ""),
            ("insurance_no", "شماره بیمه:", emp.get("insurance_no", "") if emp else ""),
            ("tax_year", "سال مالی:", str(emp.get("tax_year", 1403)) if emp else "1403"),
        ]

        vars_map = {}
        for key, lbl, init_val in fields:
            f = tk.Frame(d, bg=p["bg"])
            f.pack(fill="x", padx=15, pady=4)
            tk.Label(f, text=lbl, font=fa(9, "bold"), bg=p["bg"], fg=p["text"], width=20, anchor="e").pack(side="right")
            v = tk.StringVar(value=init_val)
            tk.Entry(f, textvariable=v, font=fa(9), width=25).pack(side="right", padx=6)
            vars_map[key] = v

        def _save():
            try:
                data = {k: v.get().strip() for k, v in vars_map.items()}
                data["base_salary"] = float(data["base_salary"])
                if emp:
                    pr.update_employee(emp["id"], data, user=self.current_user)
                else:
                    pr.create_employee(data, user=self.current_user)
                d.destroy()
                self._refresh_employees()
                messagebox.showinfo("موفقیت", "اطلاعات پرسنل با موفقیت ذخیره شد.")
            except Exception as e:
                messagebox.showerror("خطا", str(e))

        pill_button(d, "ذخیره پرونده", command=_save).pack(pady=15)

    def _show_add_slip_dialog(self):
        if not self.selected_run_id:
            messagebox.showwarning("هشدار", "لطفاً ابتدا یک دوره حقوق را انتخاب کنید.")
            return

        employees = pr.list_employees(status="active", user=self.current_user)
        if not employees:
            messagebox.showwarning("هشدار", "هیچ پرسنل فعالی تعریف نشده است. ابتدا پرسنل جدید ایجاد کنید.")
            return

        d = tk.Toplevel(self)
        d.title("محاسبه و ثبت فیش حقوقی پرسنل")
        d.geometry("480x580")
        d.grab_set()

        p = self.palette
        d.config(bg=p["bg"])

        # انتخاب پرسنل
        f_emp = tk.Frame(d, bg=p["bg"])
        f_emp.pack(fill="x", padx=15, pady=8)
        tk.Label(f_emp, text="انتخاب پرسنل:", font=fa(9, "bold"), bg=p["bg"], fg=p["text"]).pack(side="right", padx=6)

        emp_map = {f"{e['full_name']} ({e['personnel_code']})": e["id"] for e in employees}
        v_emp_lbl = tk.StringVar(value=list(emp_map.keys())[0])
        cb_emp = ttk.Combobox(f_emp, textvariable=v_emp_lbl, values=list(emp_map.keys()), state="readonly", font=fa(9), width=30)
        cb_emp.pack(side="right", padx=6)

        # پیش‌فرض مزایا از تنظیمات ثبت‌شده همان سال؛ در نبود تنظیمات صفر.
        cfg_defaults = {"housing": 0, "food": 0, "child": 0}
        try:
            first_emp = employees[0]
            cfg = pr.get_payroll_config(
                first_emp.get("tax_country", "IR"),
                first_emp.get("tax_year", 1403),
                user=self.current_user,
            )
            cfg_defaults = {
                "housing": cfg.get("housing_allowance_default", 0) or 0,
                "food": cfg.get("food_allowance_default", 0) or 0,
                "child": cfg.get("child_allowance_per_child", 0) or 0,
            }
        except Exception:
            pass

        fields = [
            ("worked_days", "کارکرد (روز):", "30"),
            ("overtime_hours", "ساعات اضافه‌کاری:", "0"),
            ("housing_allowance", "حق مسکن (تومان):", str(int(cfg_defaults.get("housing", 0)))),
            ("food_allowance", "بن کارگری/غذا (تومان):", str(int(cfg_defaults.get("food", 0)))),
            ("child_allowance", "حق اولاد (تومان):", str(int(cfg_defaults.get("child", 0)))),
            ("other_allowances", "سایر مزایا/پاداش:", "0"),
            ("advance_deduction", "مساعده حقوق:", "0"),
            ("loan_deduction", "اقساط وام (خالی = کسر خودکار اقساط سررسید):", ""),
            ("other_deductions", "سایر کسورات:", "0"),
        ]

        vars_map = {}
        for key, lbl, init_val in fields:
            f = tk.Frame(d, bg=p["bg"])
            f.pack(fill="x", padx=15, pady=3)
            tk.Label(f, text=lbl, font=fa(9, "bold"), bg=p["bg"], fg=p["text"], width=20, anchor="e").pack(side="right")
            v = tk.StringVar(value=init_val)
            tk.Entry(f, textvariable=v, font=fa(9), width=20).pack(side="right", padx=6)
            vars_map[key] = v

        def _save():
            try:
                emp_id = emp_map[v_emp_lbl.get()]
                slip_data = {}
                for k, v in vars_map.items():
                    text = v.get().strip()
                    if k == "loan_deduction" and not text:
                        continue  # خالی = کسر خودکار اقساط سررسید از فیش
                    slip_data[k] = float(text or 0)
                pr.save_slip_in_run(self.selected_run_id, emp_id, slip_data, user=self.current_user)
                d.destroy()
                self._refresh_slips_table()
                self._refresh_kpis()
                messagebox.showinfo("موفقیت", "فیش حقوقی با موفقیت محاسبه و ثبت شد.")
            except Exception as e:
                messagebox.showerror("خطا", str(e))

        pill_button(d, "🧮 محاسبه و ثبت فیش", command=_save).pack(pady=15)

    def _approve_current_run(self):
        if not self.selected_run_id:
            return
        if messagebox.askyesno("تأیید دوره", "آیا از تأیید نهایی این دوره حقوق اطمینان دارید؟"):
            try:
                pr.approve_payroll_run(
                    self.selected_run_id,
                    approved_by=self.current_user.get("username", "admin"),
                    user=self.current_user,
                )
                self._refresh_runs()
                messagebox.showinfo("موفقیت", "دوره حقوق تأیید شد.")
            except Exception as err:
                messagebox.showerror("خطا", str(err))

    def _mark_current_run_paid(self):
        if not self.selected_run_id:
            return
        if messagebox.askyesno("ثبت پرداخت", "آیا کلیه فیش‌های این دوره به وضعیت «پرداخت‌شده» تغییر یابند؟"):
            try:
                pr.mark_payroll_run_paid(self.selected_run_id, user=self.current_user)
                self._refresh_runs()
                messagebox.showinfo("موفقیت", "پرداخت حقوق ثبت شد.")
            except Exception as err:
                messagebox.showerror("خطا", str(err))

    def _delete_current_run(self):
        if not self.selected_run_id:
            return
        if messagebox.askyesno("حذف دوره", "آیا از حذف کامل این دوره حقوق و فیش‌های آن اطمینان دارید؟"):
            try:
                pr.delete_payroll_run(self.selected_run_id, user=self.current_user)
                self._refresh()
            except Exception as err:
                messagebox.showerror("خطا", str(err))

    def _export_payslip_pdf(self):
        sel = self.slips_tree.selection()
        if not sel:
            messagebox.showwarning("راهنما", "لطفاً ابتدا یک فیش حقوقی را از جدول انتخاب کنید تا فایل PDF آن ساخته شود.")
            return
        slip_id = int(sel[0])
        try:
            path = pr.export_payslip_pdf(slip_id, user=self.current_user)
            messagebox.showinfo("موفقیت PDF", f"فیش حقوقی PDF صادر شد:\n{path}")
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در ایجاد PDF: {e}")

    def _export_excel(self):
        if not self.selected_run_id:
            messagebox.showwarning("هشدار", "لطفاً ابتدا یک دوره حقوق را انتخاب کنید.")
            return
        try:
            path = pr.export_payroll_excel(self.selected_run_id, user=self.current_user)
            messagebox.showinfo("موفقیت اکسل", f"لیست حقوق و دستمزد در فایل اکسل ذخیره شد:\n{path}")
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در ایجاد اکسل: {e}")
