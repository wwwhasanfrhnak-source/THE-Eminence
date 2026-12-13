"""تب عملکرد مهندسین."""

import tkinter as tk
from tkinter import ttk
from typing import Optional

from electrocalc.core import performance as perf
from electrocalc.ui.font_system import fa
from electrocalc.ui.design_system import icon_button
from electrocalc.ui.premium_components import (
    ChartCanvas,
    KpiCard,
    PageHeader,
    SurfaceCard,
    family_of,
    money_text,
)
from electrocalc.ui.scrollable_frame import ScrollableFrame


class PerformanceTab(ScrollableFrame):
    def __init__(self, parent, app):
        palette = app.palette
        super().__init__(parent, padding=18, bg=palette["bg"])
        self.app = app
        self.palette = palette
        self.period_var = tk.StringVar(master=self, value="month")
        self._refresh_job = None  # job برای تاخیر refresh
        self.build_ui()
        self._refresh_bg()

    def _can(self, permission):
        user = getattr(self.app, "current_user", None)
        if not user:
            return False
        from electrocalc.auth import permissions as perms_module
        return perms_module.has_permission(user, permission)

    def _can_see_all(self):
        return self._can("performance.view_all")

    def build_ui(self):
        p = self.palette
        host = self.inner

        header = PageHeader(
            host, p,
            title="عملکرد مهندسین",
            subtitle="ساعات کار، گزارش‌ها و توزیع پروژه‌ها",
            eyebrow="تحلیل عملکرد",
        )
        header.pack(fill="x", pady=(0, 14))

        fbox = tk.Frame(header.actions, bg=p["bg"])
        fbox.pack(side="left")

        tk.Label(fbox, text="بازه:", bg=p["bg"], fg=p["muted"],
                 font=fa(9, "regular")).pack(side="right", padx=(0, 5))

        for val, label in [("week", "این هفته"),
                           ("month", "این ماه"),
                           ("all", "کل")]:
            ttk.Radiobutton(fbox, text=label, value=val,
                            variable=self.period_var,
                            command=self.refresh).pack(side="right", padx=5)

        icon_button(fbox, "refresh", self.refresh).pack(side="left", padx=10)

        if self._can_see_all():
            self.kpi_frame = tk.Frame(host, bg=p["bg"])
            self.kpi_frame.pack(fill="x", pady=(0, 14))
            for column in range(4):
                self.kpi_frame.columnconfigure(column, weight=1)

        hours_card = SurfaceCard(
            host, p, title="ساعات کار مهندسان",
            subtitle="مقایسه‌ی ساعت ثبت‌شده در بازه", height=300,
        )
        hours_card.pack(fill="x", pady=(0, 12))
        self.hours_chart = ChartCanvas(hours_card.body, p, kind="hbar",
                                       height=230)
        self.hours_chart.pack(fill="both", expand=True)

        line_card = SurfaceCard(
            host, p, title="فعالیت گزارش‌دهی",
            subtitle="تعداد گزارش‌های ثبت‌شده در ۷ روز اخیر", height=280,
        )
        line_card.pack(fill="x", pady=(0, 12))
        self.line_chart = ChartCanvas(line_card.body, p, kind="area",
                                      height=210)
        self.line_chart.pack(fill="both", expand=True)

        pie_card = SurfaceCard(
            host, p, title="توزیع پروژه‌ها",
            subtitle="سهم هر مهندس از پروژه‌های فعال", height=300,
        )
        pie_card.pack(fill="x", pady=(0, 12))
        self.pie_chart = ChartCanvas(pie_card.body, p, kind="donut",
                                     height=230)
        self.pie_chart.pack(fill="both", expand=True)

        table_card = SurfaceCard(
            host, p, title="جدول عملکرد",
            subtitle="خلاصه‌ی کامل شاخص‌های هر مهندس",
        )
        table_card.pack(fill="both", expand=True, pady=(0, 8))

        cols = ("username", "full_name", "hours", "reports",
                "approved", "rejected", "projects", "expenses")
        self.tree = ttk.Treeview(table_card.body, columns=cols,
                                 show="headings", height=10)

        headers = {
            "username": "نام کاربری", "full_name": "نام کامل",
            "hours": "ساعت کار", "reports": "گزارش",
            "approved": "تأییدشده", "rejected": "رد‌شده",
            "projects": "پروژه", "expenses": "هزینه",
        }
        widths = {
            "username": 100, "full_name": 150,
            "hours": 90, "reports": 80, "approved": 90,
            "rejected": 80, "projects": 80, "expenses": 120,
        }

        for col in cols:
            self.tree.heading(col, text=headers[col])
            self.tree.column(col, width=widths[col],
                             anchor="center" if col != "full_name" else "w",
                             stretch=(col in ("full_name", "expenses")))

        scroll = ttk.Scrollbar(table_card.body, orient="vertical",
                               command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y")
        self.tree.pack(side="right", fill="both", expand=True)

    # ========================================================
    def _refresh_bg(self):
        """پرس‌وجوهای دیتابیس در پس‌زمینه اجرا می‌شوند تا UI قفل نشود."""
        # لغو job قبلی (debounce)
        if self._refresh_job is not None:
            try:
                self.after_cancel(self._refresh_job)
            except Exception:
                pass
            self._refresh_job = None

        period = self.period_var.get()

        def _worker():
            # عملیات خواندنی دیتابیس (I/O-bound) در ThreadPool
            data = perf.get_summary_period(period)

            if not self._can_see_all() and self.app.current_user:
                username = self.app.current_user["username"]
                data["hours"] = [(u, h) for u, h in data["hours"] if u == username]
                data["expenses"] = [(u, e) for u, e in data["expenses"]
                                    if u == username]

            # weekly activity هم در همین worker خوانده می‌شود (یک پرس‌وجو دیگر)
            weekly = perf.get_weekly_report_activity()
            return data, weekly

        def _callback(result):
            data, weekly = result
            self._draw_kpi(data)
            self._draw_hours_chart(data["hours"])
            self._draw_line_chart_from_weekly(weekly)
            self._draw_pie_chart(data["projects"])
            self._fill_table(data)

        def _error_cb(exc):
            print(f"خطا در بازخوانی عملکرد: {exc}")

        # submit_io → ThreadPool (I/O-bound)
        self.app.bg_processor.submit_io(
            _worker, callback=_callback, error_callback=_error_cb
        )

    def refresh(self):
        """ورودی عمومی برای دکمه refresh و تغییر بازه."""
        self._refresh_bg()

    def _draw_line_chart_from_weekly(self, weekly):
        labels = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه",
                  "چهارشنبه", "پنجشنبه", "جمعه"]
        values = [value for _, value in weekly]
        self.line_chart.set_series(
            labels[:len(values)] or labels,
            [{"name": "گزارش", "values": values or [0],
              "color": self.palette["info"]}],
            animate=False,
        )

    # ============ KPI ============
    def _draw_kpi(self, data):
        if not self._can_see_all():
            return

        for widget in self.kpi_frame.winfo_children():
            widget.destroy()

        p = self.palette
        total_hours = sum(h for _, h in data["hours"])
        total_reports = sum(r["total"] for r in data["reports"].values())
        total_approved = sum(r["approved"] for r in data["reports"].values())
        total_engineers = len(data["hours"])

        cards = [
            ("مهندسین فعال", total_engineers, "نفر", "◉", p["accent"],
             [value for _, value in data["hours"]] or [0, 0]),
            ("ساعت کل", f"{total_hours:,.0f}", "ساعت", "◷", p["success"],
             [value for _, value in data["hours"]] or [0, 0]),
            ("گزارش کل", total_reports, "گزارش", "◫", p["info"],
             [r["total"] for r in data["reports"].values()] or [0, 0]),
            ("تأییدشده", total_approved, "گزارش", "✓", p["warning"],
             [r["approved"] for r in data["reports"].values()] or [0, 0]),
        ]

        for column, (title, value, caption, icon, accent, series) in enumerate(cards):
            card = KpiCard(self.kpi_frame, p, title=title, value=value,
                           caption=caption, icon=icon, accent=accent,
                           series=series)
            card.grid(row=0, column=column, sticky="nsew",
                      padx=(0 if column == 3 else 6, 0))

    # ============ نمودار میله‌ای افقی ============
    def _draw_hours_chart(self, hours_data):
        self.hours_chart.set_series(
            [name for name, _ in hours_data[:10]],
            [{"name": "ساعت کار",
              "values": [value for _, value in hours_data[:10]],
              "color": self.palette["accent"]}],
            animate=False,
        )

    # ============ نمودار خطی ============
    def _draw_line_chart(self):
        data = perf.get_weekly_report_activity()
        labels = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه",
                  "چهارشنبه", "پنجشنبه", "جمعه"]
        values = [value for _, value in data]
        self.line_chart.set_series(
            labels[:len(values)] or labels,
            [{"name": "گزارش", "values": values or [0],
              "color": self.palette["info"]}],
            animate=False,
        )

    # ============ پای‌چارت ============
    def _draw_pie_chart(self, projects_data):
        self.pie_chart.set_donut(
            projects_data[:8], center_label="پروژه", animate=False)

    # ============ جدول ============
    def _fill_table(self, data):
        for item in self.tree.get_children():
            self.tree.delete(item)

        usernames = set()
        for u, _ in data["hours"]:
            usernames.add(u)
        for u in data["reports"].keys():
            usernames.add(u)
        for u, _ in data["expenses"]:
            usernames.add(u)
        for u, _ in data["projects"]:
            usernames.add(u)

        if not self._can_see_all() and self.app.current_user:
            usernames = {self.app.current_user["username"]}

        if not usernames:
            return

        hours_map = dict(data["hours"])
        expenses_map = dict(data["expenses"])
        projects_map = dict(data["projects"])

        from electrocalc.auth import users as users_module

        for username in sorted(usernames):
            user_row = users_module.get_user(username)
            full_name = (user_row["full_name"] if user_row
                         and user_row["full_name"] else username)

            hours = hours_map.get(username, 0)
            reports = data["reports"].get(username, {"total": 0, "approved": 0,
                                                     "rejected": 0, "pending": 0})
            projects = projects_map.get(username, 0)
            expenses = expenses_map.get(username, 0)

            self.tree.insert("", "end", values=(
                username, full_name,
                f"{hours:,.1f}",
                reports["total"],
                reports["approved"],
                reports["rejected"],
                projects,
                money_text(expenses),
            ))
