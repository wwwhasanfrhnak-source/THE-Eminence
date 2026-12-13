"""تب مالی پروژه — درآمد، هزینه، سود."""

import tkinter as tk
from tkinter import ttk, messagebox

from electrocalc.core import finance as fin
from electrocalc.ui.font_system import fa
from electrocalc.ui.design_system import icon_button
from electrocalc.ui.labels import project_status_fa
from electrocalc.ui.premium_components import (
    ChartCanvas,
    KpiCard,
    PageHeader,
    SurfaceCard,
    SegmentedControl,
    money_text,
)
from electrocalc.ui.scrollable_frame import ScrollableFrame


class FinanceTab(ScrollableFrame):
    def __init__(self, parent, app):
        palette = app.palette
        super().__init__(parent, padding=18, bg=palette["bg"])
        self.app = app
        self.palette = palette
        self.current_user = dict(app.current_user) if app.current_user else {}

        self.period = "all"
        self.start_date = None
        self.end_date = None
        self._kpi_cards = {}

        self._build_ui()
        self._refresh()

    # ====================================================
    # UI
    # ====================================================
    def _build_ui(self):
        p = self.palette
        host = self.inner

        header = PageHeader(
            host, p,
            title="مالی پروژه‌ها",
            subtitle="تصویر یکپارچه‌ی درآمد، هزینه و سود هر پروژه",
            eyebrow="مرکز مالی",
        )
        header.pack(fill="x", pady=(0, 14))

        icon_button(
            header.actions, "pdf", self._export_pdf,
            bg="#ef4444", font=fa(10, "semibold"),
            relief="flat", padx=12, pady=4,
            size=(18, 18),
        ).pack(side="left", padx=5)

        icon_button(
            header.actions, "excel", self._export_excel,
            bg="#10b981", font=fa(10, "semibold"),
            relief="flat", padx=12, pady=4,
            size=(18, 18),
        ).pack(side="left", padx=5)

        self.period_var = tk.StringVar(value="all")
        self.segments = SegmentedControl(
            header.actions, p,
            options=[("all", "همه"), ("year", "امسال"), ("month", "ماه"),
                     ("week", "هفته"), ("today", "امروز")],
            value="all",
            command=self._select_period,
        )
        self.segments.pack(side="left", padx=(4, 8))

        kpi_grid = tk.Frame(host, bg=p["bg"])
        kpi_grid.pack(fill="x", pady=(0, 14))
        for column in range(4):
            kpi_grid.columnconfigure(column, weight=1)

        cards = [
            ("income", "درآمد کل", "💰", p["success"]),
            ("expense", "هزینه کل", "🧾", p["danger"]),
            ("profit", "سود", "📈", p["accent"]),
            ("margin", "حاشیه سود", "%", p["info"]),
        ]
        for column, (key, title, icon, accent) in enumerate(cards):
            card = KpiCard(kpi_grid, p, title=title, value="—",
                           caption="در بازه انتخابی", icon=icon,
                           accent=accent, series=[0, 0])
            card.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 3 else 6, 0))
            self._kpi_cards[key] = card

        table_card = SurfaceCard(
            host, p, title="مالی هر پروژه",
            subtitle="درآمد، هزینه، سود و حاشیه‌ی سود به تفکیک پروژه",
            height=330,
        )
        table_card.pack(fill="x", pady=(0, 14))
        self.empty_hint = tk.Label(
            table_card.header_actions, text="", anchor="e",
            bg=p["card"], fg=p["muted"],
            font=(p.get("font_family", "Vazirmatn"), 8),
        )
        self.empty_hint.pack(side="left")

        columns = ("name", "status", "income", "expense", "payroll", "profit", "margin")
        self.tree = ttk.Treeview(
            table_card.body, columns=columns, show="headings", height=6,
        )
        headings = {
            "name": "پروژه",
            "status": "وضعیت",
            "income": "درآمد",
            "expense": "هزینه",
            "payroll": "حقوق",
            "profit": "سود",
            "margin": "حاشیه",
        }
        for col, text in headings.items():
            self.tree.heading(col, text=text)
            width = 190 if col == "name" else 112
            self.tree.column(col, anchor="center", width=width,
                             stretch=(col == "name"))
        scroll = ttk.Scrollbar(table_card.body, orient="vertical",
                               command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y")
        self.tree.pack(side="right", fill="both", expand=True)

        chart_row = tk.Frame(host, bg=p["bg"])
        chart_row.pack(fill="x")
        chart_row.columnconfigure(0, weight=1)
        chart_row.columnconfigure(1, weight=1)
        chart_row.rowconfigure(0, weight=1)

        compare_card = SurfaceCard(
            chart_row, p, title="درآمد در برابر هزینه",
            subtitle="شش پروژه‌ی نخست بازه", height=320,
        )
        compare_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self.compare_chart = ChartCanvas(compare_card.body, p, kind="bar",
                                         height=250, value_formatter=money_text)
        self.compare_chart.pack(fill="both", expand=True)

        share_card = SurfaceCard(
            chart_row, p, title="سهم سود پروژه‌ها",
            subtitle="ترکیب سودآوری در بازه", height=320,
        )
        share_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.share_chart = ChartCanvas(share_card.body, p, kind="donut",
                                       height=250, value_formatter=money_text)
        self.share_chart.pack(fill="both", expand=True)

    # ====================================================
    def refresh(self):
        self._refresh()

    def _select_period(self, key):
        self.period_var.set(key)
        self._on_period_change()

    def _on_period_change(self):
        self.period = self.period_var.get()
        self.start_date = None
        self.end_date = None
        self._refresh()

    # ====================================================
    def _refresh(self):
        """پرس‌وجوهای مالی در پس‌زمینه اجرا می‌شوند."""
        def _worker():
            projects = fin.get_projects_finance(
                self.period, self.start_date, self.end_date)
            kpi = fin.get_kpi(self.period, self.start_date, self.end_date)
            return projects, kpi

        def _callback(result):
            projects, kpi = result
            self._refresh_kpi(kpi, projects)
            self._refresh_table(projects)
            self._refresh_charts(projects)

        def _error_cb(exc):
            print(f"خطا در بازخوانی مالی: {exc}")

        self.app.bg_processor.submit_io(
            _worker, callback=_callback, error_callback=_error_cb
        )

    def _refresh_kpi(self, kpi, projects):
        incomes = [p["income"] for p in projects] or [0, 0]
        expenses = [p["expense"] for p in projects] or [0, 0]
        profits = [p["profit"] for p in projects] or [0, 0]
        margins = [p["margin"] for p in projects] or [0, 0]

        self._kpi_cards["income"].set_value(
            money_text(kpi["income"]), "کل درآمد بازه", incomes)
        self._kpi_cards["expense"].set_value(
            money_text(kpi["expense"]), "کل هزینه بازه", expenses)
        self._kpi_cards["profit"].set_value(
            money_text(kpi["profit"]), "سود خالص", profits)
        self._kpi_cards["margin"].set_value(
            f"{kpi['margin']:.1f}%", "نسبت سود به درآمد", margins)

    def _refresh_table(self, projects):
        for item in self.tree.get_children():
            self.tree.delete(item)

        for project in projects:
            status_fa = project_status_fa(project["status"])
            self.tree.insert("", "end", values=(
                project["name"],
                status_fa,
                money_text(project['income']),
                money_text(project['expense']),
                money_text(project.get('payroll_cost', 0)),
                money_text(project['profit']),
                f"{project['margin']:.1f}%",
            ))

        self.empty_hint.configure(
            text="" if projects else "در این بازه هنوز پروژه‌ای ثبت نشده است."
        )

    def _refresh_charts(self, projects):
        if not projects:
            self.compare_chart.set_series([], [], animate=False)
            self.share_chart.set_donut([], animate=False)
            return

        top = projects[:6]
        short_names = [
            (project["name"][:12] + "…") if len(project["name"]) > 12
            else project["name"]
            for project in top
        ]
        incomes = [project["income"] for project in top]
        expenses = [project["expense"] for project in top]
        self.compare_chart.set_series(
            short_names,
            [
                {"name": "درآمد", "values": incomes,
                 "color": self.palette["success"]},
                {"name": "هزینه", "values": expenses,
                 "color": self.palette["danger"]},
            ],
            unit="تومان",
        )

        shares = [
            (project["name"][:16], project["profit"])
            for project in projects[:6] if project["profit"] > 0
        ]
        total_profit = sum(value for _, value in shares)
        self.share_chart.set_donut(
            shares, center_label="سود کل", unit="تومان",
        )
        if total_profit:
            self.share_chart.center_label = "سود کل"

    # ====================================================
    def _export_pdf(self):
        try:
            path = fin.build_finance_pdf(
                period=self.period,
                start_date=self.start_date, end_date=self.end_date,
            )
            messagebox.showinfo("موفق", f"PDF ساخته شد:\n{path}")
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطا", str(e))

    def _export_excel(self):
        try:
            path = fin.build_finance_excel(
                period=self.period,
                start_date=self.start_date, end_date=self.end_date,
            )
            messagebox.showinfo("موفق", f"Excel ساخته شد:\n{path}")
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطا", str(e))
