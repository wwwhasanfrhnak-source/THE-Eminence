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

        self.btn_exports = pill_button(header.actions, "خروجی‌های مالی", command=self._show_exports_dialog)
        self.btn_exports.pack(side="left", padx=4)

        # کنترل سگمنتد تب‌ها
        self.segments = SegmentedControl(
            header.actions, p,
            options=[
                ("runs", "دوره‌ها و فیش‌ها"),
                ("employees", "پرسنل"),
                ("attendance", "حضور و شیفت"),
                ("loans", "وام و مساعده"),
                ("leave", "مرخصی و مأموریت"),
                ("workshops", "کارگاه و پیمان"),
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
        self._build_leave_view()
        self._build_workshops_view()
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

        self.btn_personnel_file = pill_button(
            bar_inner, "پرونده پرسنلی", command=self._personnel_file_selected,
        )
        self.btn_personnel_file.pack(side="left", padx=4)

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
            self.leave_frame,
            self.workshops_frame,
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
        elif tab_key == "leave":
            self.leave_frame.pack(fill="both", expand=True)
            self._refresh_leave()
        elif tab_key == "workshops":
            self.workshops_frame.pack(fill="both", expand=True)
            self._refresh_workshops()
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
        elif self.current_tab == "leave":
            self._refresh_leave()
        elif self.current_tab == "workshops":
            self._refresh_workshops()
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
            getattr(self, "btn_personnel_file", None): self._can("payroll.view"),
            getattr(self, "btn_exports", None): self._can("payroll.export") or self._can("payroll.view"),
            getattr(self, "btn_save_attendance", None): self._can("payroll.attendance.manage"),
            getattr(self, "btn_shift", None): self._can("payroll.attendance.manage"),
            getattr(self, "btn_new_loan", None): self._can("payroll.loans.manage"),
            getattr(self, "btn_edit_loan", None): self._can("payroll.loans.manage"),
            getattr(self, "btn_pay_installment", None): self._can("payroll.loans.manage"),
            getattr(self, "btn_settle_loan", None): self._can("payroll.loans.manage"),
            getattr(self, "btn_cancel_loan", None): self._can("payroll.loans.manage"),
            getattr(self, "btn_new_leave", None): self._can("payroll.leave.manage"),
            getattr(self, "btn_edit_leave", None): self._can("payroll.leave.manage"),
            getattr(self, "btn_approve_leave", None): self._can("payroll.leave.manage"),
            getattr(self, "btn_reject_leave", None): self._can("payroll.leave.manage"),
            getattr(self, "btn_cancel_leave", None): self._can("payroll.leave.manage"),
            getattr(self, "btn_leave_balance", None): self._can("payroll.leave.manage"),
            getattr(self, "btn_new_workshop", None): self._can("payroll.workshops.manage"),
            getattr(self, "btn_new_contract", None): self._can("payroll.workshops.manage"),
            getattr(self, "btn_new_assignment", None): self._can("payroll.workshops.manage"),
            getattr(self, "btn_end_assignment", None): self._can("payroll.workshops.manage"),
            getattr(self, "btn_ws_report", None): self._can("payroll.view"),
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

        tk.Label(d, text="پروژه (اختیاری — برای گزارش مالی):", font=fa(9, "bold"), bg=p["bg"], fg=p["text"]).pack(anchor="e", padx=15, pady=(8, 2))
        try:
            from electrocalc.core import projects as projects_core
            projects = projects_core.list_projects()
        except Exception:
            projects = []
        proj_labels = ["—"] + [f"{prj.get('name')} (#{prj.get('id')})" for prj in projects]
        proj_map = {f"{prj.get('name')} (#{prj.get('id')})": prj.get("id") for prj in projects}
        v_project = tk.StringVar(value="—")
        ttk.Combobox(d, textvariable=v_project, values=proj_labels,
                     state="readonly", font=fa(9), width=30).pack(padx=15, pady=2)

        def _save():
            try:
                run = pr.create_payroll_run(
                    period_name=v_title.get().strip(),
                    year=int(v_year.get().strip()),
                    month=int(v_month.get().strip()),
                    created_by=self.current_user.get("username", "admin"),
                    project_id=proj_map.get(v_project.get()),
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

    # ====================================================
    # ۸) زیرتب مرخصی، غیبت و مأموریت
    # ====================================================
    def _build_leave_view(self):
        p = self.palette
        self.leave_frame = tk.Frame(self.content_container, bg=p["bg"])

        top_bar = tk.Frame(self.leave_frame, bg=p["bg"])
        top_bar.pack(fill="x", padx=10, pady=(10, 4))
        bar_inner = tk.Frame(top_bar, bg=p["card"], padx=10, pady=8)
        bar_inner.pack(fill="x")

        tk.Label(bar_inner, text="پرسنل:", font=fa(9, "bold"), bg=p["card"], fg=p["text"]).pack(side="right", padx=4)
        self.leave_emp_var = tk.StringVar(value="همه پرسنل")
        self.leave_emp_combo = ttk.Combobox(bar_inner, textvariable=self.leave_emp_var, state="readonly", font=fa(9), width=28)
        self.leave_emp_combo.pack(side="right", padx=4)
        self.leave_emp_combo.bind("<<ComboboxSelected>>", lambda _: self._refresh_leave())

        self.leave_status_var = tk.StringVar(value="همه")
        self.leave_status_combo = ttk.Combobox(
            bar_inner, textvariable=self.leave_status_var,
            values=["همه", "در انتظار", "تأییدشده", "ردشده", "لغوشده"],
            state="readonly", font=fa(9), width=12,
        )
        self.leave_status_combo.pack(side="right", padx=4)
        self.leave_status_combo.bind("<<ComboboxSelected>>", lambda _: self._refresh_leave())

        self.leave_type_var = tk.StringVar(value="همه")
        self.leave_type_combo = ttk.Combobox(bar_inner, textvariable=self.leave_type_var, state="readonly", font=fa(9), width=16)
        self.leave_type_combo.pack(side="right", padx=4)
        self.leave_type_combo.bind("<<ComboboxSelected>>", lambda _: self._refresh_leave())

        self.btn_new_leave = pill_button(bar_inner, "درخواست جدید", command=lambda: self._show_leave_dialog())
        self.btn_new_leave.pack(side="left", padx=4)
        self.btn_edit_leave = icon_button(
            bar_inner, "edit", text="ویرایش", font=fa(9, "bold"),
            bg="#f59e0b", fg="#ffffff", bd=0, relief="flat",
            cursor="hand2", padx=10, pady=4,
            command=self._edit_selected_leave, size=(22, 22),
        )
        self.btn_edit_leave.pack(side="left", padx=4)
        self.btn_approve_leave = icon_button(
            bar_inner, "approve", text="تأیید", font=fa(9, "bold"),
            bg="#10b981", fg="#ffffff", bd=0, relief="flat",
            cursor="hand2", padx=10, pady=4,
            command=self._approve_selected_leave, size=(22, 22),
        )
        self.btn_approve_leave.pack(side="left", padx=4)
        self.btn_reject_leave = icon_button(
            bar_inner, "delete", text="رد", font=fa(9, "bold"),
            bg="#ef4444", fg="#ffffff", bd=0, relief="flat",
            cursor="hand2", padx=10, pady=4,
            command=self._reject_selected_leave, size=(22, 22),
        )
        self.btn_reject_leave.pack(side="left", padx=4)
        self.btn_cancel_leave = pill_button(bar_inner, "لغو درخواست", command=self._cancel_selected_leave)
        self.btn_cancel_leave.pack(side="left", padx=4)
        self.btn_leave_balance = pill_button(bar_inner, "مانده استحقاقی", command=self._show_leave_balance_dialog)
        self.btn_leave_balance.pack(side="left", padx=4)

        req_card = SurfaceCard(self.leave_frame, p, title="درخواست‌های مرخصی، غیبت و مأموریت", subtitle="سوابق کارمند و وضعیت تأیید")
        req_card.pack(fill="both", expand=True)

        cols = ("id", "employee", "leave_type", "title", "start_date", "end_date", "days", "hours", "status")
        self.leave_tree = ttk.Treeview(req_card, columns=cols, show="headings", height=10)
        headings = {
            "id": "شناسه", "employee": "پرسنل", "leave_type": "نوع",
            "title": "عنوان", "start_date": "از تاریخ", "end_date": "تا تاریخ",
            "days": "روز", "hours": "ساعت", "status": "وضعیت",
        }
        for c, h in headings.items():
            self.leave_tree.heading(c, text=h)
            self.leave_tree.column(c, width=100, anchor="center")
        scroll_y = ttk.Scrollbar(req_card, orient="vertical", command=self.leave_tree.yview)
        self.leave_tree.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side="left", fill="y")
        self.leave_tree.pack(fill="both", expand=True, padx=8, pady=8)

        bal_card = SurfaceCard(self.leave_frame, p, title="مانده استحقاقی مرخصی", subtitle="روزهای entitled/used/remaining برای هر نوع")
        bal_card.pack(fill="both", expand=True, pady=(10, 0))

        bcols = ("employee", "leave_type", "year", "entitled", "used", "remaining")
        self.leave_bal_tree = ttk.Treeview(bal_card, columns=bcols, show="headings", height=6)
        bheadings = {
            "employee": "پرسنل", "leave_type": "نوع مرخصی", "year": "سال",
            "entitled": "استحقاقی", "used": "استفاده‌شده", "remaining": "مانده",
        }
        for c, h in bheadings.items():
            self.leave_bal_tree.heading(c, text=h)
            self.leave_bal_tree.column(c, width=120, anchor="center")
        bscroll = ttk.Scrollbar(bal_card, orient="vertical", command=self.leave_bal_tree.yview)
        self.leave_bal_tree.configure(yscrollcommand=bscroll.set)
        bscroll.pack(side="left", fill="y")
        self.leave_bal_tree.pack(fill="both", expand=True, padx=8, pady=8)

        self._leave_map = {}
        self._LEAVE_STATUS_FILTER = {
            "همه": None, "در انتظار": "pending", "تأییدشده": "approved",
            "ردشده": "rejected", "لغوشده": "cancelled",
        }

    def _refresh_leave(self):
        employees = pr.list_employees(user=self.current_user)
        labels = ["همه پرسنل"] + [
            f"{e['full_name']} ({e['personnel_code']})" for e in employees
        ]
        self.leave_emp_combo["values"] = labels
        if self.leave_emp_var.get() not in labels:
            self.leave_emp_var.set("همه پرسنل")

        catalog = pr.leave_type_catalog(user=self.current_user)
        type_labels = ["همه"] + [spec["label"] for spec in catalog.values()]
        self.leave_type_combo["values"] = type_labels
        if self.leave_type_var.get() not in type_labels:
            self.leave_type_var.set("همه")

        emp_id = None
        if self.leave_emp_var.get() != "همه پرسنل":
            emp = next(
                (e for e in employees
                 if f"{e['full_name']} ({e['personnel_code']})" == self.leave_emp_var.get()),
                None,
            )
            emp_id = emp["id"] if emp else None

        leave_type = None
        if self.leave_type_var.get() != "همه":
            leave_type = next(
                (key for key, spec in catalog.items()
                 if spec["label"] == self.leave_type_var.get()),
                None,
            )

        requests = pr.list_leave_requests(
            employee_id=emp_id,
            status=self._LEAVE_STATUS_FILTER.get(self.leave_status_var.get()),
            leave_type=leave_type,
            user=self.current_user,
        )
        name_by_id = {e["id"]: f"{e['full_name']} ({e['personnel_code']})" for e in employees}
        for item in self.leave_tree.get_children():
            self.leave_tree.delete(item)
        self._leave_map = {}
        for row in requests:
            iid = str(row["id"])
            self._leave_map[iid] = row["id"]
            self.leave_tree.insert("", "end", iid=iid, values=(
                row["id"],
                name_by_id.get(row["employee_id"], row["employee_id"]),
                row.get("leave_type_label") or row.get("leave_type"),
                row.get("title") or "—",
                row.get("start_date"),
                row.get("end_date"),
                row.get("days"),
                row.get("hours"),
                row.get("status_label") or row.get("status"),
            ))

        for item in self.leave_bal_tree.get_children():
            self.leave_bal_tree.delete(item)
        balances = pr.list_leave_balances(employee_id=emp_id, user=self.current_user)
        for row in balances:
            self.leave_bal_tree.insert("", "end", values=(
                name_by_id.get(row["employee_id"], row["employee_id"]),
                row.get("leave_type_label") or row.get("leave_type"),
                row.get("year"),
                row.get("entitled_days"),
                row.get("used_days"),
                row.get("remaining_days"),
            ))

    def _selected_leave(self):
        sel = self.leave_tree.selection()
        if not sel:
            messagebox.showwarning("هشدار", "یک درخواست را از جدول انتخاب کنید.")
            return None
        return pr.get_leave_request(self._leave_map.get(sel[0]), user=self.current_user)

    def _approve_selected_leave(self):
        req = self._selected_leave()
        if not req:
            return
        try:
            pr.approve_leave_request(req["id"], user=self.current_user)
            self._refresh_leave()
            messagebox.showinfo("موفقیت", "درخواست مرخصی تأیید و روی حضور اعمال شد.")
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))

    def _reject_selected_leave(self):
        req = self._selected_leave()
        if not req:
            return
        reason = simpledialog.askstring(
            "رد درخواست", "دلیل رد درخواست (اختیاری):", parent=self,
        )
        if reason is None:
            return
        try:
            pr.reject_leave_request(req["id"], reason=reason, user=self.current_user)
            self._refresh_leave()
            messagebox.showinfo("موفقیت", "درخواست مرخصی رد شد.")
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))

    def _cancel_selected_leave(self):
        req = self._selected_leave()
        if not req:
            return
        if req.get("status") == "approved":
            if not messagebox.askyesno(
                "لغو درخواست",
                "این درخواست تأیید و روی حضور اعمال شده است.\n"
                "با لغو، ساعت‌های آن از حضور کم و مانده برمی‌گردد. ادامه می‌دهید؟",
            ):
                return
        try:
            pr.cancel_leave_request(req["id"], user=self.current_user)
            self._refresh_leave()
            messagebox.showinfo("موفقیت", "درخواست مرخصی لغو شد.")
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))

    def _edit_selected_leave(self):
        req = self._selected_leave()
        if req:
            self._show_leave_dialog(req)

    def _show_leave_dialog(self, req=None):
        d = tk.Toplevel(self)
        d.title("ویرایش درخواست مرخصی" if req else "درخواست مرخصی/مأموریت جدید")
        d.geometry("500x560")
        d.grab_set()
        p = self.palette
        d.config(bg=p["bg"])

        employees = pr.list_employees(status="active", user=self.current_user)
        emp_labels = [f"{e['full_name']} ({e['personnel_code']})" for e in employees]
        emp_map = {f"{e['full_name']} ({e['personnel_code']})": e["id"] for e in employees}

        catalog = pr.leave_type_catalog(user=self.current_user)
        type_items = list(catalog.items())

        f_emp = tk.Frame(d, bg=p["bg"])
        f_emp.pack(fill="x", padx=15, pady=6)
        tk.Label(f_emp, text="پرسنل:", font=fa(9, "bold"), bg=p["bg"], fg=p["text"], width=18, anchor="e").pack(side="right")
        v_emp = tk.StringVar()
        if req:
            v_emp.set(f"{req.get('full_name') or ''} ({req.get('personnel_code') or ''})")
        elif emp_labels:
            v_emp.set(emp_labels[0])
        cb_emp = ttk.Combobox(f_emp, textvariable=v_emp, values=emp_labels, state="readonly", font=fa(9), width=26)
        cb_emp.pack(side="right", padx=6)
        if req:
            cb_emp.configure(state="disabled")

        f_type = tk.Frame(d, bg=p["bg"])
        f_type.pack(fill="x", padx=15, pady=4)
        tk.Label(f_type, text="نوع مرخصی:", font=fa(9, "bold"), bg=p["bg"], fg=p["text"], width=18, anchor="e").pack(side="right")
        type_labels = [spec["label"] for _, spec in type_items]
        v_type = tk.StringVar(value=(req.get("leave_type_label") if req else (type_labels[0] if type_labels else "")))
        cb_type = ttk.Combobox(f_type, textvariable=v_type, values=type_labels, state="readonly", font=fa(9), width=26)
        cb_type.pack(side="right", padx=6)

        fields = [
            ("title", "عنوان:", (req.get("title") or "") if req else ""),
            ("start_date", "از تاریخ (YYYY-MM-DD):", (req.get("start_date") or "") if req else __import__("datetime").date.today().isoformat()),
            ("end_date", "تا تاریخ (YYYY-MM-DD):", (req.get("end_date") or "") if req else __import__("datetime").date.today().isoformat()),
            ("days", "روز (برای مرخصی روزانه):", str(req.get("days") or "") if req else ""),
            ("hours", "ساعت کل (خالی = روز×۸):", str(req.get("hours") or "") if req else ""),
            ("reason", "دلیل:", (req.get("reason") or "") if req else ""),
        ]
        vars_map = {}
        for key, lbl, init in fields:
            f = tk.Frame(d, bg=p["bg"])
            f.pack(fill="x", padx=15, pady=4)
            tk.Label(f, text=lbl, font=fa(9, "bold"), bg=p["bg"], fg=p["text"], width=30, anchor="e").pack(side="right")
            v = tk.StringVar(value=str(init or ""))
            tk.Entry(f, textvariable=v, font=fa(9), width=24).pack(side="right", padx=6)
            vars_map[key] = v

        v_hourly = tk.BooleanVar(value=bool(req.get("is_hourly")) if req else False)
        f_h = tk.Frame(d, bg=p["bg"])
        f_h.pack(fill="x", padx=15, pady=4)
        tk.Label(f_h, text="مرخصی ساعتی (تک‌روز):", font=fa(9, "bold"), bg=p["bg"], fg=p["text"], width=30, anchor="e").pack(side="right")
        tk.Checkbutton(f_h, variable=v_hourly, bg=p["bg"]).pack(side="right", padx=6)

        if req:
            tk.Label(
                d,
                text="فقط درخواست‌های در انتظار قابل ویرایش هستند.",
                font=fa(8), bg=p["bg"], fg=p["muted"],
            ).pack(anchor="e", padx=15)

        def _save():
            try:
                data = {k: v.get().strip() for k, v in vars_map.items()}
                type_key = next(
                    (key for key, spec in type_items
                     if spec["label"] == v_type.get()),
                    None,
                )
                if not type_key:
                    raise ValueError("نوع مرخصی معتبر نیست.")
                data["leave_type"] = type_key
                data["is_hourly"] = v_hourly.get()
                for num_key in ("days", "hours"):
                    if data.get(num_key) not in (None, ""):
                        data[num_key] = float(data[num_key])
                    else:
                        data.pop(num_key, None)
                if req:
                    pr.update_leave_request(req["id"], data, user=self.current_user)
                else:
                    emp_id = emp_map.get(v_emp.get())
                    if not emp_id:
                        raise ValueError("پرسنل معتبر انتخاب نشده است.")
                    data["employee_id"] = emp_id
                    pr.create_leave_request(data, user=self.current_user)
                d.destroy()
                self._refresh_leave()
                messagebox.showinfo("موفقیت", "درخواست مرخصی ثبت شد.")
            except Exception as exc:
                messagebox.showerror("خطا", str(exc))

        pill_button(d, "ذخیره", command=_save).pack(pady=15)

    def _show_leave_balance_dialog(self):
        """تعریف/ویرایش مانده استحقاقی برای پرسنل انتخابی."""
        employees = pr.list_employees(status="active", user=self.current_user)
        if not employees:
            messagebox.showwarning("هشدار", "ابتدا پرسنل تعریف کنید.")
            return
        emp_id = None
        if self.leave_emp_var.get() != "همه پرسنل":
            emp = next(
                (e for e in employees
                 if f"{e['full_name']} ({e['personnel_code']})" == self.leave_emp_var.get()),
                None,
            )
            emp_id = emp["id"] if emp else None
        if not emp_id:
            emp_id = employees[0]["id"]
            self.leave_emp_var.set(
                f"{employees[0]['full_name']} ({employees[0]['personnel_code']})"
            )

        catalog = pr.leave_type_catalog(user=self.current_user)
        balance_types = [
            (key, spec["label"]) for key, spec in catalog.items() if spec["balance"]
        ]
        if not balance_types:
            return

        d = tk.Toplevel(self)
        d.title("مانده استحقاقی مرخصی")
        d.geometry("420x300")
        d.grab_set()
        p = self.palette
        d.config(bg=p["bg"])

        f_type = tk.Frame(d, bg=p["bg"])
        f_type.pack(fill="x", padx=15, pady=8)
        tk.Label(f_type, text="نوع مرخصی:", font=fa(9, "bold"), bg=p["bg"], fg=p["text"], width=16, anchor="e").pack(side="right")
        type_labels = [label for _, label in balance_types]
        v_type = tk.StringVar(value=type_labels[0])
        ttk.Combobox(f_type, textvariable=v_type, values=type_labels, state="readonly", font=fa(9), width=22).pack(side="right", padx=6)

        f_ent = tk.Frame(d, bg=p["bg"])
        f_ent.pack(fill="x", padx=15, pady=4)
        tk.Label(f_ent, text="روزهای استحقاقی سالانه:", font=fa(9, "bold"), bg=p["bg"], fg=p["text"], width=22, anchor="e").pack(side="right")
        v_ent = tk.StringVar(value="0")
        tk.Entry(f_ent, textvariable=v_ent, font=fa(9), width=14).pack(side="right", padx=6)

        f_year = tk.Frame(d, bg=p["bg"])
        f_year.pack(fill="x", padx=15, pady=4)
        tk.Label(f_year, text="سال (شمسی، خالی=جاری):", font=fa(9, "bold"), bg=p["bg"], fg=p["text"], width=22, anchor="e").pack(side="right")
        v_year = tk.StringVar()
        tk.Entry(f_year, textvariable=v_year, font=fa(9), width=14).pack(side="right", padx=6)

        def _save():
            try:
                type_key = next(key for key, label in balance_types if label == v_type.get())
                year_val = v_year.get().strip()
                pr.set_leave_balance(
                    {
                        "employee_id": emp_id,
                        "leave_type": type_key,
                        "entitled_days": float(v_ent.get() or 0),
                        "year": int(year_val) if year_val else None,
                    },
                    user=self.current_user,
                )
                d.destroy()
                self._refresh_leave()
                messagebox.showinfo("موفقیت", "مانده استحقاقی ثبت شد.")
            except Exception as exc:
                messagebox.showerror("خطا", str(exc))

        pill_button(d, "ذخیره", command=_save).pack(pady=15)

    # ====================================================
    # ۹) زیرتب کارگاه‌ها، ردیف‌های پیمان و تخصیص کارکنان
    # ====================================================
    def _build_workshops_view(self):
        p = self.palette
        self.workshops_frame = tk.Frame(self.content_container, bg=p["bg"])

        top_bar = tk.Frame(self.workshops_frame, bg=p["bg"])
        top_bar.pack(fill="x", padx=10, pady=(10, 4))
        bar_inner = tk.Frame(top_bar, bg=p["card"], padx=10, pady=8)
        bar_inner.pack(fill="x")

        self.btn_new_workshop = pill_button(
            bar_inner, "کارگاه جدید", command=self._show_workshop_dialog,
        )
        self.btn_new_workshop.pack(side="left", padx=4)
        self.btn_new_contract = pill_button(
            bar_inner, "ردیف پیمان", command=self._show_contract_dialog,
        )
        self.btn_new_contract.pack(side="left", padx=4)
        self.btn_new_assignment = pill_button(
            bar_inner, "تخصیص پرسنل", command=self._show_assignment_dialog,
        )
        self.btn_new_assignment.pack(side="left", padx=4)
        self.btn_end_assignment = pill_button(
            bar_inner, "پایان تخصیص", command=self._end_selected_assignment,
        )
        self.btn_end_assignment.pack(side="left", padx=4)
        self.btn_ws_report = pill_button(
            bar_inner, "گزارش هزینه حقوق", command=self._show_workshop_report,
        )
        self.btn_ws_report.pack(side="left", padx=4)

        mid = tk.Frame(self.workshops_frame, bg=p["bg"])
        mid.pack(fill="both", expand=True, padx=10, pady=4)
        mid.columnconfigure(0, weight=1)
        mid.columnconfigure(1, weight=1)
        mid.rowconfigure(0, weight=1)

        left_card = SurfaceCard(
            mid, p, title="کارگاه‌ها", subtitle="تعریف و وضعیت کارگاه‌ها",
        )
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        wcols = ("title", "code", "location", "manager", "status")
        self.workshop_tree = ttk.Treeview(left_card, columns=wcols, show="headings", height=8)
        for c, h in {
            "title": "عنوان", "code": "کد", "location": "محل",
            "manager": "مدیر", "status": "وضعیت",
        }.items():
            self.workshop_tree.heading(c, text=h)
            self.workshop_tree.column(c, width=110, anchor="center")
        self.workshop_tree.pack(fill="both", expand=True, padx=8, pady=8)
        self.workshop_tree.bind("<<TreeviewSelect>>", self._on_workshop_select)

        right_card = SurfaceCard(
            mid, p, title="ردیف‌های پیمان", subtitle="اقلام قراردادهای کارگاه",
        )
        right_card.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        ccols = ("title", "contract_no", "qty", "unit_price", "status")
        self.contract_tree = ttk.Treeview(right_card, columns=ccols, show="headings", height=8)
        for c, h in {
            "title": "عنوان", "contract_no": "شماره قرارداد", "qty": "مقدار",
            "unit_price": "فی", "status": "وضعیت",
        }.items():
            self.contract_tree.heading(c, text=h)
            self.contract_tree.column(c, width=110, anchor="center")
        self.contract_tree.pack(fill="both", expand=True, padx=8, pady=8)

        assign_card = SurfaceCard(
            self.workshops_frame, p, title="تخصیص کارکنان",
            subtitle="تخصیص پرسنل به کارگاه یا ردیف پیمان با درصد سهم",
        )
        assign_card.pack(fill="both", expand=True, padx=10, pady=(4, 10))
        acols = ("employee", "workshop", "contract_item", "start", "end", "pct", "status")
        self.assignment_tree = ttk.Treeview(assign_card, columns=acols, show="headings", height=7)
        for c, h in {
            "employee": "پرسنل", "workshop": "کارگاه", "contract_item": "ردیف پیمان",
            "start": "شروع", "end": "پایان", "pct": "٪", "status": "وضعیت",
        }.items():
            self.assignment_tree.heading(c, text=h)
            self.assignment_tree.column(c, width=110, anchor="center")
        self.assignment_tree.pack(fill="both", expand=True, padx=8, pady=8)

        self._ws_map = {}
        self._contract_map = {}
        self._assign_map = {}
        self._selected_workshop_id = None

    def _refresh_workshops(self):
        workshops = pr.list_workshops(user=self.current_user)
        for item in self.workshop_tree.get_children():
            self.workshop_tree.delete(item)
        self._ws_map = {}
        status_map = {"active": "فعال", "inactive": "غیرفعال"}
        for row in workshops:
            iid = str(row["id"])
            self._ws_map[iid] = row["id"]
            self.workshop_tree.insert("", "end", iid=iid, values=(
                row.get("title"), row.get("code") or "—",
                row.get("location") or "—", row.get("manager_name") or "—",
                status_map.get(row.get("status"), row.get("status")),
            ))
        self._fill_contracts(self._selected_workshop_id)

        for item in self.assignment_tree.get_children():
            self.assignment_tree.delete(item)
        self._assign_map = {}
        rows = pr.list_work_assignments(user=self.current_user)
        for row in rows:
            iid = str(row["id"])
            self._assign_map[iid] = row["id"]
            self.assignment_tree.insert("", "end", iid=iid, values=(
                row.get("employee_name") or "—",
                row.get("workshop_title") or "—",
                row.get("contract_item_title") or "—",
                row.get("start_date") or "—",
                row.get("end_date") or "—",
                f"{row.get('allocation_percent') or 0:,.0f}",
                "باز" if row.get("is_open") else "پایان‌یافته",
            ))

    def _on_workshop_select(self, _event=None):
        sel = self.workshop_tree.selection()
        self._selected_workshop_id = (
            self._ws_map.get(sel[0]) if sel else None
        )
        self._fill_contracts(self._selected_workshop_id)

    def _fill_contracts(self, workshop_id):
        for item in self.contract_tree.get_children():
            self.contract_tree.delete(item)
        self._contract_map = {}
        status_map = {"active": "فعال", "completed": "تکمیل‌شده", "cancelled": "باطل"}
        for row in pr.list_contract_items(workshop_id=workshop_id, user=self.current_user):
            iid = str(row["id"])
            self._contract_map[iid] = row["id"]
            self.contract_tree.insert("", "end", iid=iid, values=(
                row.get("title"), row.get("contract_no") or "—",
                f"{row.get('quantity') or 0:,.0f}",
                f"{row.get('unit_price') or 0:,.0f}",
                status_map.get(row.get("status"), row.get("status")),
            ))

    def _dialog_frame(self, title, width=460, height=420):
        d = tk.Toplevel(self)
        d.title(title)
        d.geometry(f"{width}x{height}")
        d.grab_set()
        d.config(bg=self.palette["bg"])
        return d

    def _show_workshop_dialog(self):
        d = self._dialog_frame("کارگاه جدید", 440, 380)
        fields = {}
        specs = [
            ("code", "کد کارگاه (اختیاری):"),
            ("title", "عنوان کارگاه *:"),
            ("location", "محل:"),
            ("manager_name", "مدیر کارگاه:"),
        ]
        for key, lbl in specs:
            f = tk.Frame(d, bg=self.palette["bg"])
            f.pack(fill="x", padx=15, pady=4)
            tk.Label(f, text=lbl, font=fa(9, "bold"), bg=self.palette["bg"],
                     fg=self.palette["text"], width=24, anchor="e").pack(side="right")
            v = tk.StringVar()
            tk.Entry(f, textvariable=v, font=fa(9), width=26).pack(side="right", padx=6)
            fields[key] = v
        f = tk.Frame(d, bg=self.palette["bg"])
        f.pack(fill="x", padx=15, pady=4)
        tk.Label(f, text="وضعیت:", font=fa(9, "bold"), bg=self.palette["bg"],
                 fg=self.palette["text"], width=24, anchor="e").pack(side="right")
        status_var = tk.StringVar(value="active")
        ttk.Combobox(f, textvariable=status_var, values=["active", "inactive"],
                     state="readonly", font=fa(9), width=10).pack(side="right", padx=6)

        def _save():
            try:
                pr.save_workshop(
                    {k: v.get().strip() for k, v in fields.items()} | {"status": status_var.get()},
                    user=self.current_user,
                )
                d.destroy()
                self._refresh_workshops()
                messagebox.showinfo("موفقیت", "کارگاه ثبت شد.")
            except Exception as exc:
                messagebox.showerror("خطا", str(exc), parent=d)

        pill_button(d, "ذخیره", command=_save).pack(pady=14)

    def _show_contract_dialog(self):
        workshops = pr.list_workshops(user=self.current_user)
        if not workshops:
            messagebox.showinfo("اطلاع", "ابتدا یک کارگاه تعریف کنید.")
            return
        ws_labels = [w["title"] for w in workshops]
        ws_map = {w["title"]: w["id"] for w in workshops}
        d = self._dialog_frame("ردیف پیمان جدید", 440, 480)

        f = tk.Frame(d, bg=self.palette["bg"])
        f.pack(fill="x", padx=15, pady=4)
        tk.Label(f, text="کارگاه:", font=fa(9, "bold"), bg=self.palette["bg"],
                 fg=self.palette["text"], width=24, anchor="e").pack(side="right")
        v_ws = tk.StringVar(value=ws_labels[0])
        ttk.Combobox(f, textvariable=v_ws, values=ws_labels, state="readonly",
                     font=fa(9), width=24).pack(side="right", padx=6)

        fields = {}
        for key, lbl in [
            ("title", "عنوان ردیف پیمان *:"), ("contract_no", "شماره قرارداد:"),
            ("unit", "واحد:"), ("quantity", "مقدار:"), ("unit_price", "فی:"),
            ("start_date", "تاریخ شروع (YYYY-MM-DD):"), ("end_date", "تاریخ پایان:"),
        ]:
            f = tk.Frame(d, bg=self.palette["bg"])
            f.pack(fill="x", padx=15, pady=4)
            tk.Label(f, text=lbl, font=fa(9, "bold"), bg=self.palette["bg"],
                     fg=self.palette["text"], width=26, anchor="e").pack(side="right")
            v = tk.StringVar()
            tk.Entry(f, textvariable=v, font=fa(9), width=22).pack(side="right", padx=6)
            fields[key] = v

        def _save():
            try:
                data = {k: v.get().strip() for k, v in fields.items()}
                data["workshop_id"] = ws_map[v_ws.get()]
                for num_key in ("quantity", "unit_price"):
                    data[num_key] = float(data[num_key]) if data[num_key] else 0
                for date_key in ("start_date", "end_date"):
                    if not data[date_key]:
                        data.pop(date_key, None)
                pr.save_contract_item(data, user=self.current_user)
                d.destroy()
                self._refresh_workshops()
                messagebox.showinfo("موفقیت", "ردیف پیمان ثبت شد.")
            except Exception as exc:
                messagebox.showerror("خطا", str(exc), parent=d)

        pill_button(d, "ذخیره", command=_save).pack(pady=14)

    def _show_assignment_dialog(self):
        employees = pr.list_employees(status="active", user=self.current_user)
        workshops = pr.list_workshops(user=self.current_user)
        contracts = pr.list_contract_items(user=self.current_user)
        if not employees or not workshops:
            messagebox.showinfo("اطلاع", "ابتدا پرسنل و کارگاه تعریف کنید.")
            return
        emp_labels = [f"{e['full_name']} ({e['personnel_code']})" for e in employees]
        emp_map = {lbl: e["id"] for lbl, e in zip(emp_labels, employees)}
        ws_labels = [w["title"] for w in workshops]
        ws_map = {w["title"]: w["id"] for w in workshops}
        ci_labels = ["—"] + [c["title"] for c in contracts]
        ci_map = {c["title"]: c["id"] for c in contracts}

        d = self._dialog_frame("تخصیص پرسنل به کارگاه/پیمان", 460, 460)

        combos = {}
        for key, lbl, values in [
            ("employee", "پرسنل:", emp_labels),
            ("workshop", "کارگاه:", ws_labels),
            ("contract", "ردیف پیمان (اختیاری):", ci_labels),
        ]:
            f = tk.Frame(d, bg=self.palette["bg"])
            f.pack(fill="x", padx=15, pady=4)
            tk.Label(f, text=lbl, font=fa(9, "bold"), bg=self.palette["bg"],
                     fg=self.palette["text"], width=26, anchor="e").pack(side="right")
            v = tk.StringVar(value=values[0])
            ttk.Combobox(f, textvariable=v, values=values, state="readonly",
                         font=fa(9), width=26).pack(side="right", padx=6)
            combos[key] = v

        fields = {}
        for key, lbl in [
            ("start_date", "تاریخ شروع (YYYY-MM-DD) *:"),
            ("end_date", "تاریخ پایان (اختیاری):"),
            ("allocation_percent", "درصد تخصیص:"),
        ]:
            f = tk.Frame(d, bg=self.palette["bg"])
            f.pack(fill="x", padx=15, pady=4)
            tk.Label(f, text=lbl, font=fa(9, "bold"), bg=self.palette["bg"],
                     fg=self.palette["text"], width=30, anchor="e").pack(side="right")
            v = tk.StringVar(value="100" if key == "allocation_percent" else "")
            tk.Entry(f, textvariable=v, font=fa(9), width=20).pack(side="right", padx=6)
            fields[key] = v

        def _save():
            try:
                ci = combos["contract"].get()
                pr.assign_work(
                    {
                        "employee_id": emp_map[combos["employee"].get()],
                        "workshop_id": ws_map[combos["workshop"].get()],
                        "contract_item_id": ci_map.get(ci) if ci != "—" else None,
                        "start_date": fields["start_date"].get().strip(),
                        "end_date": fields["end_date"].get().strip() or None,
                        "allocation_percent": float(fields["allocation_percent"].get() or 100),
                    },
                    user=self.current_user,
                )
                d.destroy()
                self._refresh_workshops()
                messagebox.showinfo("موفقیت", "تخصیص پرسنل ثبت شد.")
            except Exception as exc:
                messagebox.showerror("خطا", str(exc), parent=d)

        pill_button(d, "ثبت تخصیص", command=_save).pack(pady=14)

    def _end_selected_assignment(self):
        sel = self.assignment_tree.selection()
        if not sel:
            messagebox.showwarning("هشدار", "یک تخصیص را از جدول انتخاب کنید.")
            return
        try:
            pr.end_work_assignment(
                self._assign_map.get(sel[0]), user=self.current_user,
            )
            self._refresh_workshops()
            messagebox.showinfo("موفقیت", "تخصیص پایان یافت.")
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))

    def _show_workshop_report(self):
        d = self._dialog_frame("گزارش هزینه حقوق کارگاه", 400, 300)
        workshops = pr.list_workshops(user=self.current_user)
        ws_labels = ["همه"] + [w["title"] for w in workshops]
        ws_map = {w["title"]: w["id"] for w in workshops}

        f = tk.Frame(d, bg=self.palette["bg"])
        f.pack(fill="x", padx=15, pady=8)
        tk.Label(f, text="کارگاه:", font=fa(9, "bold"), bg=self.palette["bg"],
                 fg=self.palette["text"], width=20, anchor="e").pack(side="right")
        v_ws = tk.StringVar(value="همه")
        ttk.Combobox(f, textvariable=v_ws, values=ws_labels, state="readonly",
                     font=fa(9), width=24).pack(side="right", padx=6)

        f2 = tk.Frame(d, bg=self.palette["bg"])
        f2.pack(fill="x", padx=15, pady=4)
        tk.Label(f2, text="سال (شمسی):", font=fa(9, "bold"), bg=self.palette["bg"],
                 fg=self.palette["text"], width=20, anchor="e").pack(side="right")
        v_year = tk.StringVar()
        tk.Entry(f2, textvariable=v_year, font=fa(9), width=12).pack(side="right", padx=6)
        tk.Label(f2, text="ماه:", font=fa(9, "bold"), bg=self.palette["bg"],
                 fg=self.palette["text"], width=8, anchor="e").pack(side="right")
        v_month = tk.StringVar()
        tk.Entry(f2, textvariable=v_month, font=fa(9), width=8).pack(side="right", padx=6)

        def _show():
            try:
                year = int(v_year.get().strip())
                month = int(v_month.get().strip())
            except ValueError:
                messagebox.showerror("خطا", "سال و ماه باید عدد باشند.", parent=d)
                return
            try:
                report = pr.workshop_payroll_report(
                    workshop_id=ws_map.get(v_ws.get()),
                    year=year, month=month, user=self.current_user,
                )
            except Exception as exc:
                messagebox.showerror("خطا", str(exc), parent=d)
                return
            d.destroy()
            win = tk.Toplevel(self)
            win.title("گزارش هزینه حقوق کارگاه")
            win.geometry("760x480")
            win.config(bg=self.palette["bg"])
            cols = ("employee", "workshop", "gross", "net", "pct")
            tree = ttk.Treeview(win, columns=cols, show="headings")
            for c, h in {
                "employee": "پرسنل", "workshop": "کارگاه",
                "gross": "ناخالص سهم", "net": "خالص سهم", "pct": "٪",
            }.items():
                tree.heading(c, text=h)
                tree.column(c, width=130, anchor="center")
            ws_titles = {w["id"]: w["title"] for w in workshops}
            for r in report["rows"]:
                tree.insert("", "end", values=(
                    r.get("employee_name") or "—",
                    ws_titles.get(r.get("workshop_id"), "—"),
                    f"{r['allocated_gross']:,.0f}",
                    f"{r['allocated_net']:,.0f}",
                    f"{r.get('allocation_percent') or 0:,.0f}",
                ))
            tree.pack(fill="both", expand=True, padx=10, pady=10)
            tk.Label(
                win,
                text=f"جمع ناخالص: {report['total_gross']:,.0f} | جمع خالص: {report['total_net']:,.0f}",
                font=fa(11, "bold"), bg=self.palette["bg"], fg=self.palette["text"],
            ).pack(pady=8)

        pill_button(d, "نمایش", command=_show).pack(pady=14)

    # ====================================================
    # پرونده پرسنلی: قرارداد، احکام، تحت‌تکفل و سوابق
    # ====================================================
    def _show_personnel_file_dialog(self, employee_id):
        summary = pr.personnel_file_summary(employee_id, user=self.current_user)
        emp = summary["employee"]
        d = tk.Toplevel(self)
        d.title(f"پرونده پرسنلی — {emp.get('full_name')} ({emp.get('personnel_code')})")
        d.geometry("820x640")
        d.grab_set()
        p = self.palette
        d.config(bg=p["bg"])

        tk.Label(
            d,
            text=f"{emp.get('full_name')} | {emp.get('personnel_code')} | {emp.get('job_title') or '—'}",
            font=fa(12, "bold"), bg=p["bg"], fg=p["text"],
        ).pack(pady=(10, 4))

        notebook = ttk.Notebook(d)
        notebook.pack(fill="both", expand=True, padx=10, pady=6)

        contracts = summary["contracts"]
        tab_contracts = tk.Frame(notebook, bg=p["bg"])
        notebook.add(tab_contracts, text=f"قراردادها ({len(contracts)})")
        ct = ttk.Treeview(
            tab_contracts,
            columns=("contract_no", "contract_type_label", "start_date", "end_date", "job_title", "status_label"),
            show="headings", height=12,
        )
        for c, h in {
            "contract_no": "شماره", "contract_type_label": "نوع",
            "start_date": "شروع", "end_date": "پایان",
            "job_title": "سمت", "status_label": "وضعیت",
        }.items():
            ct.heading(c, text=h)
            ct.column(c, width=110, anchor="center")
        ct.pack(fill="both", expand=True, padx=6, pady=6)
        for r in contracts:
            ct.insert("", "end", values=(
                r.get("contract_no") or "—", r.get("contract_type_label"),
                r.get("start_date") or "—", r.get("end_date") or "—",
                r.get("job_title") or "—", r.get("status_label"),
            ))

        tab_decrees = tk.Frame(notebook, bg=p["bg"])
        notebook.add(tab_decrees, text=f"احکام ({len(summary['decrees'])})")
        dt = ttk.Treeview(
            tab_decrees,
            columns=("decree_no", "decree_type_label", "title", "issue_date", "effective_date", "status_label"),
            show="headings", height=12,
        )
        for c, h in {
            "decree_no": "شماره حکم", "decree_type_label": "نوع",
            "title": "عنوان", "issue_date": "صدور", "effective_date": "اجرا",
            "status_label": "وضعیت",
        }.items():
            dt.heading(c, text=h)
            dt.column(c, width=110, anchor="center")
        dt.pack(fill="both", expand=True, padx=6, pady=6)
        for r in summary["decrees"]:
            dt.insert("", "end", values=(
                r.get("decree_no") or "—", r.get("decree_type_label"),
                r.get("title"), r.get("issue_date") or "—",
                r.get("effective_date") or "—", r.get("status_label"),
            ))

        tab_deps = tk.Frame(notebook, bg=p["bg"])
        notebook.add(tab_deps, text=f"تحت تکفل ({len(summary['dependents'])})")
        pt = ttk.Treeview(
            tab_deps,
            columns=("full_name", "relation_label", "national_id", "birth_date", "is_insured"),
            show="headings", height=12,
        )
        for c, h in {
            "full_name": "نام", "relation_label": "نسبت", "national_id": "کد ملی",
            "birth_date": "تاریخ تولد", "is_insured": "بیمه",
        }.items():
            pt.heading(c, text=h)
            pt.column(c, width=110, anchor="center")
        pt.pack(fill="both", expand=True, padx=6, pady=6)
        for r in summary["dependents"]:
            pt.insert("", "end", values=(
                r.get("full_name"), r.get("relation_label"),
                r.get("national_id") or "—", r.get("birth_date") or "—",
                "بله" if r.get("is_insured") else "خیر",
            ))

        tab_hist = tk.Frame(notebook, bg=p["bg"])
        notebook.add(tab_hist, text=f"سوابق ({len(summary['history'])})")
        ht = ttk.Treeview(
            tab_hist,
            columns=("event_date", "event_type_label", "title", "from_value", "to_value"),
            show="headings", height=12,
        )
        for c, h in {
            "event_date": "تاریخ", "event_type_label": "نوع",
            "title": "عنوان", "from_value": "از", "to_value": "به",
        }.items():
            ht.heading(c, text=h)
            ht.column(c, width=110, anchor="center")
        ht.pack(fill="both", expand=True, padx=6, pady=6)
        for r in summary["history"]:
            ht.insert("", "end", values=(
                r.get("event_date") or "—", r.get("event_type_label"),
                r.get("title"), r.get("from_value") or "—", r.get("to_value") or "—",
            ))

        # دکمه‌های افزودن
        if self._can("payroll.employees.manage"):
            btn_row = tk.Frame(d, bg=p["bg"])
            btn_row.pack(fill="x", padx=10, pady=(0, 10))
            pill_button(btn_row, "➕ قرارداد", command=lambda: self._personnel_add(employee_id, "contract")).pack(side="left", padx=4)
            pill_button(btn_row, "➕ حکم", command=lambda: self._personnel_add(employee_id, "decree")).pack(side="left", padx=4)
            pill_button(btn_row, "➕ تحت تکفل", command=lambda: self._personnel_add(employee_id, "dependent")).pack(side="left", padx=4)
            pill_button(btn_row, "➕ سابقه", command=lambda: self._personnel_add(employee_id, "history")).pack(side="left", padx=4)
            pill_button(btn_row, "🧮 مزیت", command=lambda: self._personnel_add_extended(employee_id, "benefit")).pack(side="left", padx=4)
            pill_button(btn_row, "🧾 معافیت مالیاتی", command=lambda: self._personnel_add_extended(employee_id, "tax_exemption")).pack(side="left", padx=4)
            pill_button(btn_row, "💰 تسویه", command=lambda: self._personnel_add_extended(employee_id, "settlement")).pack(side="left", padx=4)

    def _personnel_add(self, employee_id, kind):
        titles = {
            "contract": "قرارداد جدید",
            "decree": "حکم کارگزینی جدید",
            "dependent": "فرد تحت تکفل جدید",
            "history": "رویداد سابقه استخدامی",
        }
        specs = {
            "contract": [
                ("contract_no", "شماره قرارداد:"), ("contract_type", "نوع (permanent/temporary/part_time/project/other):"),
                ("start_date", "شروع (YYYY-MM-DD):"), ("end_date", "پایان:"),
                ("job_title", "سمت:"), ("work_location", "محل کار:"),
            ],
            "decree": [
                ("decree_no", "شماره حکم:"), ("decree_type", "نوع (appointment/transfer/promotion/salary/mission/discipline/termination/other):"),
                ("title", "عنوان *:"), ("issue_date", "تاریخ صدور:"),
                ("effective_date", "تاریخ اجرا:"), ("description", "توضیح:"),
            ],
            "dependent": [
                ("full_name", "نام *:"), ("relation", "نسبت (spouse/child/father/mother/sibling/other):"),
                ("national_id", "کد ملی:"), ("birth_date", "تاریخ تولد:"),
            ],
            "history": [
                ("event_type", "نوع (hire/transfer/promotion/salary_change/contract/leave/termination/other):"),
                ("event_date", "تاریخ (YYYY-MM-DD):"), ("title", "عنوان *:"),
                ("from_value", "از:"), ("to_value", "به:"), ("description", "توضیح:"),
            ],
        }
        d = tk.Toplevel(self)
        d.title(titles[kind])
        d.geometry("460x420")
        d.grab_set()
        p = self.palette
        d.config(bg=p["bg"])
        vars_map = {}
        for key, lbl in specs[kind]:
            f = tk.Frame(d, bg=p["bg"])
            f.pack(fill="x", padx=15, pady=4)
            tk.Label(f, text=lbl, font=fa(8, "bold"), bg=p["bg"], fg=p["text"],
                     width=42, anchor="e").pack(side="right")
            v = tk.StringVar()
            tk.Entry(f, textvariable=v, font=fa(9), width=26).pack(side="right", padx=6)
            vars_map[key] = v

        if kind == "dependent":
            insured_var = tk.BooleanVar(value=False)
            f = tk.Frame(d, bg=p["bg"])
            f.pack(fill="x", padx=15, pady=4)
            tk.Label(f, text="دارای بیمه:", font=fa(9, "bold"), bg=p["bg"], fg=p["text"], width=42, anchor="e").pack(side="right")
            tk.Checkbutton(f, variable=insured_var, bg=p["bg"]).pack(side="right", padx=6)
        else:
            insured_var = None

        def _save():
            try:
                data = {k: v.get().strip() for k, v in vars_map.items()}
                data["employee_id"] = employee_id
                if kind == "contract":
                    if not data.get("contract_type"):
                        data["contract_type"] = "permanent"
                    for k in ("start_date", "end_date"):
                        if not data.get(k):
                            data.pop(k, None)
                    pr.save_employee_contract(data, user=self.current_user)
                elif kind == "decree":
                    data["record_history"] = True
                    for k in ("issue_date", "effective_date"):
                        if not data.get(k):
                            data.pop(k, None)
                    pr.save_employee_decree(data, user=self.current_user)
                elif kind == "dependent":
                    data["is_insured"] = bool(insured_var and insured_var.get())
                    for k in ("national_id", "birth_date"):
                        if not data.get(k):
                            data.pop(k, None)
                    pr.save_employee_dependent(data, user=self.current_user)
                elif kind == "history":
                    for k in ("event_date", "from_value", "to_value", "description"):
                        if not data.get(k):
                            data.pop(k, None)
                    pr.add_employee_history(data, user=self.current_user)
                d.destroy()
                messagebox.showinfo("موفقیت", "ثبت شد.")
            except Exception as exc:
                messagebox.showerror("خطا", str(exc), parent=d)

        pill_button(d, "ذخیره", command=_save).pack(pady=14)

    def _personnel_file_selected(self):
        sel = self.emp_tree.selection()
        if not sel:
            messagebox.showwarning("هشدار", "یک پرسنل را از جدول انتخاب کنید.")
            return
        try:
            self._show_personnel_file_dialog(int(sel[0]))
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))

    # ====================================================
    # مزایا، معافیت مالیاتی و تسویه‌حساب (در پرونده پرسنلی)
    # ====================================================
    def _personnel_add_extended(self, employee_id, kind):
        """فرم‌های افزودن مزایا/معافیت/تسویه — الحاقی به پرونده پرسنلی."""
        specs = {
            "benefit": [
                ("kind", "نوع (eidi/seniority/child_allowance):"),
                ("year", "سال (شمسی):"),
                ("months_worked", "ماه کارکرد (فقط عیدی، اختیاری):"),
            ],
            "tax_exemption": [
                ("exemption_type", "نوع (insurance/family/disability/charity/regional/other):"),
                ("title", "عنوان:"),
                ("amount", "مبلغ ماهانه:"),
                ("period_start", "شروع (YYYY-MM-DD):"),
                ("period_end", "پایان:"),
            ],
            "settlement": [
                ("settlement_date", "تاریخ تسویه (YYYY-MM-DD):"),
                ("status", "وضعیت (draft/paid):"),
                ("notes", "یادداشت:"),
            ],
        }
        titles = {
            "benefit": "محاسبه مزیت",
            "tax_exemption": "معافیت مالیاتی",
            "settlement": "تسویه‌حساب",
        }
        d = tk.Toplevel(self)
        d.title(titles[kind])
        d.geometry("460x360")
        d.grab_set()
        p = self.palette
        d.config(bg=p["bg"])
        vars_map = {}
        defaults = {
            "benefit": {"kind": "eidi", "year": "1403"},
            "tax_exemption": {"exemption_type": "other", "status": "active"},
            "settlement": {"status": "draft"},
        }
        for key, lbl in specs[kind]:
            f = tk.Frame(d, bg=p["bg"])
            f.pack(fill="x", padx=15, pady=4)
            tk.Label(f, text=lbl, font=fa(8, "bold"), bg=p["bg"], fg=p["text"],
                     width=46, anchor="e").pack(side="right")
            v = tk.StringVar(value=defaults.get(kind, {}).get(key, ""))
            tk.Entry(f, textvariable=v, font=fa(9), width=26).pack(side="right", padx=6)
            vars_map[key] = v

        def _save():
            try:
                data = {k: v.get().strip() for k, v in vars_map.items()}
                data["employee_id"] = employee_id
                if kind == "benefit":
                    mw = data.pop("months_worked", "")
                    result = pr.run_benefit_calculation(
                        data.pop("kind"), employee_id,
                        int(data.pop("year") or 1403),
                        months_worked=float(mw) if mw else None,
                        user=self.current_user,
                    )
                    messagebox.showinfo(
                        "نتیجه محاسبه",
                        f"مبلغ: {result['amount']:,.0f}\nضریب: {result.get('factor')}",
                    )
                elif kind == "tax_exemption":
                    amount = float(data.pop("amount") or 0)
                    for k in ("period_start", "period_end"):
                        if not data.get(k):
                            data.pop(k, None)
                    data["amount"] = amount
                    data.setdefault("status", "active")
                    pr.save_tax_exemption(data, user=self.current_user)
                    messagebox.showinfo("موفقیت", "معافیت مالیاتی ثبت شد.")
                elif kind == "settlement":
                    calc = pr.calculate_settlement(
                        employee_id,
                        settlement_date=data.get("settlement_date") or None,
                        user=self.current_user,
                    )
                    pr.save_settlement(
                        {
                            "employee_id": employee_id,
                            "settlement_date": data.get("settlement_date") or None,
                            "total_amount": calc["total_amount"],
                            "breakdown": calc["breakdown"],
                            "status": data.get("status") or "draft",
                            "notes": data.get("notes") or "",
                        },
                        user=self.current_user,
                    )
                    messagebox.showinfo(
                        "تسویه‌حساب",
                        f"مبلغ کل: {calc['total_amount']:,.0f}\n"
                        + "\n".join(
                            f"- {b['label']}: {b['amount']:,.0f}" for b in calc["breakdown"]
                        ),
                    )
                d.destroy()
            except Exception as exc:
                messagebox.showerror("خطا", str(exc), parent=d)

        pill_button(d, "ذخیره", command=_save).pack(pady=14)

    # ====================================================
    # خروجی‌های بانکی/بیمه/مالیات
    # ====================================================
    def _show_exports_dialog(self):
        d = tk.Toplevel(self)
        d.title("خروجی‌های مالی")
        d.geometry("420x340")
        d.grab_set()
        p = self.palette
        d.config(bg=p["bg"])
        tk.Label(d, text="خروجی‌های بانکی، بیمه و مالیات", font=fa(14, "bold"),
                 bg=p["bg"], fg=p["text"]).pack(pady=10)

        f = tk.Frame(d, bg=p["bg"])
        f.pack(fill="x", padx=15, pady=6)
        tk.Label(f, text="سال (شمسی):", font=fa(9, "bold"), bg=p["bg"], fg=p["text"],
                 width=14, anchor="e").pack(side="right")
        v_year = tk.StringVar(value="1403")
        tk.Entry(f, textvariable=v_year, font=fa(9), width=10).pack(side="right", padx=6)
        tk.Label(f, text="ماه:", font=fa(9, "bold"), bg=p["bg"], fg=p["text"],
                 width=8, anchor="e").pack(side="right")
        v_month = tk.StringVar()
        tk.Entry(f, textvariable=v_month, font=fa(9), width=8).pack(side="right", padx=6)

        def _run(kind):
            try:
                year = int(v_year.get().strip())
                month = int(v_month.get().strip()) if v_month.get().strip() else None
            except ValueError:
                messagebox.showerror("خطا", "سال و ماه باید عدد باشند.", parent=d)
                return
            try:
                if kind == "bank":
                    if not month:
                        raise ValueError("برای فایل بانکی ماه الزامی است.")
                    res = pr.export_bank_file(year, month, user=self.current_user)
                    messagebox.showinfo("موفقیت", f"فایل بانکی ذخیره شد:\n{res['path']}")
                elif kind == "insurance":
                    if not month:
                        raise ValueError("برای گزارش بیمه ماه الزامی است.")
                    rep = pr.insurance_report(year, month, user=self.current_user)
                    messagebox.showinfo(
                        "گزارش بیمه",
                        f"جمع بیمه: {rep['total_insurance']:,.0f}\n"
                        f"کارمند: {rep['total_employee_insurance']:,.0f} | "
                        f"کارفرما: {rep['total_employer_insurance']:,.0f}",
                    )
                elif kind == "tax":
                    rep = pr.tax_report(year, month=month, user=self.current_user)
                    messagebox.showinfo(
                        "گزارش مالیات",
                        f"جمع مالیات: {rep['total_tax']:,.0f}\n"
                        f"تعداد رکورد: {len(rep['rows'])}",
                    )
                elif kind == "tax_csv":
                    res = pr.export_tax_report_csv(year, month=month, user=self.current_user)
                    messagebox.showinfo("موفقیت", f"فایل مالیات ذخیره شد:\n{res['path']}")
            except Exception as exc:
                messagebox.showerror("خطا", str(exc), parent=d)

        row = tk.Frame(d, bg=p["bg"])
        row.pack(fill="x", padx=15, pady=10)
        pill_button(row, "🏦 فایل بانکی", command=lambda: _run("bank")).pack(side="left", padx=4)
        pill_button(row, "🛡️ گزارش بیمه", command=lambda: _run("insurance")).pack(side="left", padx=4)
        pill_button(row, "📊 گزارش مالیات", command=lambda: _run("tax")).pack(side="left", padx=4)
        pill_button(row, "📄 خروجی مالیات", command=lambda: _run("tax_csv")).pack(side="left", padx=4)
