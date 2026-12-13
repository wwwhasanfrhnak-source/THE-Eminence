"""داشبورد مدیریتی — کارت‌های آماری، درآمد و نمودارهای تحلیلی."""

import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from datetime import datetime

import customtkinter as ctk

from electrocalc.config import themes as themes_module
from electrocalc.core import dashboard as db_stats
from electrocalc.core.income_trends import get_financial_dashboard
from electrocalc.ui.font_system import fa, mono
from electrocalc.ui.ctk_ui import CARD_RADIUS, soft_tint, ui_font
from electrocalc.ui.design_system import ACTION_ICONS, AnimatedButton, TOKENS
from electrocalc.ui.labels import project_status_fa
from electrocalc.ui.premium_components import (
    ChartCanvas,
    KpiCard,
    PageHeader,
    money_text,
)
from electrocalc.ui.scrollable_frame import ScrollableFrame
from electrocalc.utils.paths import assets_dir
from electrocalc.ui.zoom import photo_image


def _get_colors():
    try:
        from electrocalc.core import settings as settings_module
        theme_name = settings_module.get_setting("app_theme", "light")
    except Exception:
        theme_name = "light"
    palette = themes_module.get_palette(theme_name)
    keys = ("bg", "card", "surface_alt", "border", "text", "muted", "accent",
            "danger", "success", "warning", "info", "active_bg",
            "accent_soft", "font_family", "chart")
    return {key: palette[key] for key in keys if key in palette}


def _family(colors):
    return colors.get("font_family") or TOKENS["font_family"]


class SectionCard(ctk.CTkFrame):
    """کارت سطح‌دار با هدر عنوان و بدنه‌ی آزاد."""

    def __init__(self, parent, title, icon, palette, height=265, **kwargs):
        super().__init__(
            parent, fg_color=palette["card"], corner_radius=CARD_RADIUS,
            border_width=1, border_color=palette["border"], height=height, **kwargs,
        )
        self.pack_propagate(False)
        self.palette = palette
        family = _family(palette)

        header = tk.Frame(self, bg=palette["card"])
        header.pack(fill="x", padx=16, pady=(13, 0))
        tk.Label(header, text=icon, bg=palette["card"],
                 fg=palette["accent"],
                 font=("Segoe UI Emoji", 12)).pack(side="right")
        tk.Label(header, text=title, fg=palette["text"],
                 bg=palette["card"], anchor="e",
                 font=fa(11, "semibold")).pack(side="right", padx=(0, 7))

        tk.Frame(self, height=1, bg=palette["border"]).pack(
            fill="x", padx=16, pady=(9, 0))

        self.content = tk.Frame(self, bg=palette["card"])
        self.content.pack(fill="both", expand=True, padx=8, pady=(6, 10))


class RevenueCard(ctk.CTkFrame):
    def __init__(self, parent, title, icon, accent, palette):
        super().__init__(
            parent, fg_color=palette["card"], corner_radius=CARD_RADIUS,
            border_width=1, border_color=palette["border"], height=112,
        )
        self.pack_propagate(False)
        self.palette = palette
        family = _family(palette)

        body = tk.Frame(self, bg=palette["card"])
        body.pack(fill="both", expand=True, padx=15, pady=11)

        header = tk.Frame(body, bg=palette["card"])
        header.pack(fill="x")
        tk.Label(header, text="●", fg=accent, bg=palette["card"],
                 font=fa(8, "regular")).pack(side="left")
        tk.Label(header, text=title, fg=palette["muted"],
                 bg=palette["card"], anchor="e",
                 font=fa(9, "semibold")).pack(side="right")
        tk.Label(header, text=icon, fg=accent,
                 bg=palette["card"],
                 font=("Segoe UI Emoji", 12)).pack(side="right", padx=(0, 6))

        self.invoiced = tk.Label(body, text="—", fg=palette["text"],
                                 bg=palette["card"], anchor="e",
                                 font=fa(14, "semibold"))
        self.invoiced.pack(fill="x", pady=(8, 0))
        self.received = tk.Label(body, text="وصول‌شده: —", fg=accent,
                                 bg=palette["card"], anchor="e",
                                 font=fa(9, "semibold"))
        self.received.pack(fill="x")

    def set_values(self, invoiced, received):
        self.invoiced.configure(text=money_text(invoiced))
        self.received.configure(text=f"وصول‌شده: {money_text(received)}")


class DashboardTab(ScrollableFrame):
    REFRESH_MS = 5000

    def __init__(self, parent, app):
        palette = getattr(app, "palette", None) or _get_colors()
        super().__init__(parent, padding=TOKENS["space_lg"] - 4, bg=palette["bg"])
        self.app = app
        self.colors = palette
        self._income_refresh_job = None
        self._income_poll_job = None
        self._income_thread = None
        self._income_results = queue.Queue()
        self._stats_refresh_job = None
        self._stats_poll_job = None
        self._stats_thread = None
        self._stats_results = queue.Queue()
        self._destroyed = False
        self._status_icon_img = None
        self.build_ui()
        self.bind("<Destroy>", self._on_destroy, add="+")
        self.after(200, self.refresh)
        self._schedule_income_refresh()

    # ------------------------------------------------------------------ UI
    def build_ui(self):
        host, c = self.inner, self.colors

        header = PageHeader(
            host, c,
            title="داشبورد مدیریتی",
            subtitle="تصویر زنده‌ی پروژه‌ها، درآمد و عملکرد تیم",
            eyebrow="نمای کلی",
        )
        header.pack(fill="x", pady=(0, TOKENS["space_md"]))

        self._action_button(header.actions, "refresh", "بروزرسانی",
                            self.refresh, c["accent"])
        self._action_button(header.actions, "excel", "Excel",
                            self.export_excel, c["success"])
        self._action_button(header.actions, "pdf", "PDF",
                            self.export_pdf_pro, c["danger"])

        live = tk.Frame(header.actions, bg=c["bg"])
        live.pack(side="left", padx=(10, 4))
        tk.Label(live, text="●", bg=c["bg"], fg=c["success"],
                 font=(_family(c), 9)).pack(side="right")
        tk.Label(live, text="به‌روزرسانی زنده هر ۵ ثانیه", bg=c["bg"],
                 fg=c["muted"], font=(_family(c), 8)).pack(
            side="right", padx=(5, 0))

        self.kpi_row = tk.Frame(host, bg=c["bg"])
        self.kpi_row.pack(fill="x", pady=(0, TOKENS["space_md"]))
        for column in range(5):
            self.kpi_row.columnconfigure(column, weight=1)

        revenue_row = tk.Frame(host, bg=c["bg"])
        revenue_row.pack(fill="x", pady=(0, TOKENS["space_md"]))
        for column in range(4):
            revenue_row.columnconfigure(column, weight=1)
        self.revenue_cards = {}
        for column, (key, title, icon, accent) in enumerate((
                ("all", "کل درآمد", "", c["accent"]),
                ("today", "امروز", "", c["success"]),
                ("week", "این هفته", "", c["info"]),
                ("month", "این ماه", "", c["warning"]))):
            card = RevenueCard(revenue_row, title, icon, accent, c)
            card.grid(row=0, column=column, sticky="nsew",
                      padx=(0 if column == 3 else 6, 0))
            self.revenue_cards[key] = card

        charts_row = tk.Frame(host, bg=c["bg"])
        charts_row.pack(fill="x", pady=(0, TOKENS["space_md"]))
        for column in range(3):
            charts_row.columnconfigure(column, weight=1)

        self.line_card = SectionCard(charts_row, "ساعات کار هفتگی", "◵", c, height=268)
        self.line_card.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
        self.line_chart = ChartCanvas(self.line_card.content, c, kind="area",
                                      height=210)
        self.line_chart.pack(fill="both", expand=True)

        self.pie_card = SectionCard(charts_row, "وضعیت پروژه‌ها", "◒", c, height=268)
        self.pie_card.grid(row=0, column=1, sticky="nsew", padx=6)
        self.pie_chart = ChartCanvas(self.pie_card.content, c, kind="donut",
                                     height=210)
        self.pie_chart.pack(fill="both", expand=True)

        self.donut_card = SectionCard(charts_row, "سهم هزینه‌ها", "◔", c, height=268)
        self.donut_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.donut_chart = ChartCanvas(self.donut_card.content, c, kind="donut",
                                       height=210)
        self.donut_chart.pack(fill="both", expand=True)

        status_row = tk.Frame(host, bg=c["bg"])
        status_row.pack(fill="x", pady=(0, TOKENS["space_md"]))
        for column in range(3):
            status_row.columnconfigure(column, weight=1)

        self.status_card = SectionCard(status_row, "وضعیت کلی پروژه‌ها", "✓", c, height=250)
        self.status_card.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
        self.status_body = tk.Frame(self.status_card.content, bg=c["card"])
        self.status_body.pack(fill="both", expand=True, padx=6, pady=2)

        self.hbars_card = SectionCard(status_row, "ساعات کار تیم", "◫", c, height=250)
        self.hbars_card.grid(row=0, column=1, sticky="nsew", padx=6)
        self.hbars_chart = ChartCanvas(self.hbars_card.content, c, kind="hbar",
                                       height=195)
        self.hbars_chart.pack(fill="both", expand=True)

        self.vbars_card = SectionCard(status_row, "هزینه به تفکیک پروژه", "◈", c, height=250)
        self.vbars_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.vbars_chart = ChartCanvas(self.vbars_card.content, c, kind="bar",
                                       height=195)
        self.vbars_chart.pack(fill="both", expand=True)

        # کارت منابع انسانی و حقوق
        self.hr_card = SectionCard(host, "منابع انسانی و حقوق", "👥", c, height=120)
        self.hr_card.pack(fill="x", pady=(0, TOKENS["space_md"]))
        self.hr_body = tk.Frame(self.hr_card.content, bg=c["card"])
        self.hr_body.pack(fill="both", expand=True, padx=10, pady=8)

        self.income_charts = {}
        specs = [("daily", "روند درآمد روزانه · ۳۰ روز", "area"),
                 ("weekly", "روند درآمد هفتگی · ۱۲ هفته", "area"),
                 ("monthly", "روند درآمد ماهانه · ۱۲ ماه", "area"),
                 ("yearly", "مقایسه درآمد سالانه", "bar")]
        for row_spec in (specs[:2], specs[2:]):
            row = tk.Frame(host, bg=c["bg"])
            row.pack(fill="x", pady=(0, TOKENS["space_md"]))
            for column in range(2):
                row.columnconfigure(column, weight=1)
            for column, (key, title, kind) in enumerate(row_spec):
                card = SectionCard(row, title, "↗", c, height=285)
                card.grid(row=0, column=column, sticky="nsew",
                          padx=(0, 6) if column == 0 else (6, 0))
                chart = ChartCanvas(card.content, c, kind=kind, height=225)
                chart.pack(fill="both", expand=True)
                self.income_charts[key] = chart

    def _action_button(self, parent, icon, fallback_text, command, color):
        button = AnimatedButton(
            parent, ACTION_ICONS.get(icon, icon), text=fallback_text,
            command=command, size=(18, 18), bg=color, fg="#FFFFFF",
            padx=10, pady=5,
            font=ui_font(_family(self.colors), 9, "semibold"),
        )
        button.pack(side="right", padx=4)

    # ------------------------------------------------------------- refresh
    def refresh(self):
        # تمام کوئری‌های داشبورد در thread پس‌زمینه اجرا می‌شوند تا
        # رابط کاربری Tkinter قفل نشود؛ رندر بعد از رسیدن نتیجه انجام می‌شود.
        self._start_stats_refresh()
        self._start_income_refresh()

    # ------------------------------------------------------ stats payload
    def _collect_stats(self):
        """همه داده‌های داشبورد را در یک رفت‌وبرگشت thread جمع می‌کند."""
        stats = db_stats.get_summary()
        return {
            "summary": stats,
            "status_counts": db_stats.project_status_counts(),
            "expenses_projects": db_stats.expenses_per_project(),
            "hours_engineers": db_stats.hours_per_engineer(),
            "weekly_hours": self._weekly_hours_bulk(),
            "hr_items": self._collect_hr_items(),
        }

    def _weekly_hours_bulk(self):
        """ساعات ۷ روز اخیر با یک کوئری GROUP BY (به‌جای ۷ کوئری جدا)."""
        from datetime import timedelta
        from electrocalc.data.database import get_connection
        today = datetime.now().date()
        start = (today - timedelta(days=6)).isoformat()
        try:
            connection = get_connection()
            try:
                rows = connection.execute(
                    "SELECT work_date, COALESCE(SUM(hours),0) AS s "
                    "FROM timesheets WHERE work_date >= ? "
                    "GROUP BY work_date",
                    (start,),
                ).fetchall()
            finally:
                connection.close()
        except Exception:
            return [0] * 7
        by_day = {r["work_date"]: r["s"] for r in rows}
        return [
            by_day.get((today - timedelta(days=offset)).isoformat(), 0)
            for offset in range(6, -1, -1)
        ]

    def _collect_hr_items(self):
        """آیتم‌های کارت منابع انسانی — فقط داده، بدون دست‌کاری ویجت."""
        try:
            from electrocalc.core import payroll as pr

            employees = pr.list_employees(status="active")
            runs = pr.list_payroll_runs()
            latest = runs[0] if runs else None
            pending_leaves = len(pr.list_leave_requests(status="pending"))
            active_loans = len(pr.list_loans(status="active"))
            workshops = len(pr.list_workshops())
            return [
                ("پرسنل فعال", str(len(employees))),
                ("دوره جاری",
                 latest.get("period_name", "—") if latest else "—"),
                ("جمع خالص",
                 money_text(latest.get("total_net", 0)) if latest else "—"),
                ("مرخصی در انتظار", str(pending_leaves)),
                ("وام فعال", str(active_loans)),
                ("کارگاه", str(workshops)),
            ]
        except Exception:
            return None

    def _start_stats_refresh(self):
        if self._destroyed or (
            self._stats_thread and self._stats_thread.is_alive()
        ):
            return

        def load():
            try:
                self._stats_results.put((True, self._collect_stats()))
            except Exception as exc:
                self._stats_results.put((False, str(exc)))

        self._stats_thread = threading.Thread(
            target=load, name="dashboard-stats", daemon=True
        )
        self._stats_thread.start()
        self._poll_stats_result()

    def _poll_stats_result(self):
        self._stats_poll_job = None
        if self._destroyed:
            return
        try:
            success, result = self._stats_results.get_nowait()
        except queue.Empty:
            if self._stats_thread and self._stats_thread.is_alive():
                self._stats_poll_job = self.after(
                    100, self._poll_stats_result
                )
            return
        self._stats_thread = None
        if not success:
            print(f"Dashboard stats refresh failed: {result}")
            return
        self._render_operational_stats(result)

    def _render_operational_stats(self, payload):
        stats = payload["summary"]
        c = self.colors
        for widget in self.kpi_row.winfo_children():
            widget.destroy()

        entries = [
            ("پروژه‌ها", stats["projects"], "پروژه ثبت‌شده", "◫", c["info"]),
            ("کاربران", stats["users"], "کاربر فعال", "◉", c["accent"]),
            ("ساعت کار", f"{stats['total_hours']:,.0f}", "ساعت ثبت‌شده", "◷", c["success"]),
            ("هزینه‌ها", money_text(stats['total_expenses']), "هزینه‌های ثبت‌شده", "▽", c["danger"]),
            ("ارزش مصالح", money_text(stats['total_materials']), "مصالح ثبت‌شده", "◈", c["warning"]),
        ]
        for column, (title, value, caption, icon, accent) in enumerate(entries):
            card = KpiCard(self.kpi_row, c, title=title, value=value,
                           caption=caption, icon=icon, accent=accent,
                           series=[0, 0])
            card.grid(row=0, column=column, sticky="nsew",
                      padx=(0 if column == 4 else 6, 0))

        self._draw_line_chart(payload["weekly_hours"])
        self._draw_pie_chart(payload["status_counts"])
        self._draw_expenses_donut(payload["expenses_projects"])
        self._draw_hbars(payload["hours_engineers"])
        self._draw_vbars(payload["expenses_projects"])
        self._render_project_status(stats, payload["status_counts"])
        self._render_hr_stats(payload["hr_items"])

    def _render_hr_stats(self, items):
        """خلاصه منابع انسانی و حقوق — داده از payload پس‌زمینه می‌آید."""
        c = self.colors
        family = _family(c)
        for widget in self.hr_body.winfo_children():
            widget.destroy()
        if items is None:
            tk.Label(
                self.hr_body, text="داده‌ای برای نمایش وجود ندارد",
                bg=c["card"], fg=c["muted"], font=ui_font(family, 9),
            ).pack()
            return
        for idx, (label, value) in enumerate(items):
            cell = tk.Frame(self.hr_body, bg=c["card"])
            cell.grid(row=0, column=idx, sticky="nsew", padx=4)
            self.hr_body.columnconfigure(idx, weight=1)
            tk.Label(
                cell, text=value, bg=c["card"], fg=c["text"],
                font=ui_font(family, 13, "bold"),
            ).pack()
            tk.Label(
                cell, text=label, bg=c["card"], fg=c["muted"],
                font=ui_font(family, 8),
            ).pack()

    # --------------------------------------------------------- project card
    def _render_project_status(self, stats, status_counts):
        c = self.colors
        family = _family(c)
        for widget in self.status_body.winfo_children():
            widget.destroy()

        top = tk.Frame(self.status_body, bg=c["card"])
        top.pack(fill="x", pady=(2, 8))

        icon_holder = tk.Frame(top, bg=c["card"], width=54, height=54)
        icon_holder.pack(side="right", padx=(0, 12))
        icon_holder.pack_propagate(False)
        try:
            if self._status_icon_img is None:
                from PIL import Image, ImageDraw
                img_path = assets_dir() / "icon.png"
                img = Image.open(img_path).convert("RGBA").resize((52, 52), Image.LANCZOS)
                mask = Image.new("L", (52, 52), 0)
                ImageDraw.Draw(mask).ellipse((0, 0, 51, 51), fill=255)
                img.putalpha(mask)
                self._status_icon_img = photo_image(img)
            tk.Label(icon_holder, image=self._status_icon_img, bg=c["card"]).place(
                relx=0.5, rely=0.5, anchor="center")
        except Exception:
            tk.Label(icon_holder, text="🏗", bg=soft_tint(c["info"], c),
                     fg=c["text"], font=("Segoe UI Emoji", 20)).place(
                relx=0.5, rely=0.5, anchor="center")

        text_block = tk.Frame(top, bg=c["card"])
        text_block.pack(side="right", fill="both", expand=True)
        tk.Label(text_block, text=f"{stats['projects']:,} پروژه در جریان",
                 bg=c["card"], fg=c["text"], anchor="e",
                 font=fa(15, "bold")).pack(anchor="e")
        pending = stats["pending_reports"] + stats["pending_expenses"]
        tk.Label(text_block,
                 text=f"{pending} مورد در انتظار تأیید — پیگیری لازم است",
                 bg=c["card"], fg=c["muted"], anchor="e",
                 font=fa(8, "regular")).pack(anchor="e", pady=(4, 0))

        data = [
            (project_status_fa(label), value)
            for label, value in status_counts
        ]
        total = sum(value for _, value in data) or 1
        colors = c.get("chart") or [c["accent"]]
        for index, (label, value) in enumerate(data[:5]):
            color = colors[index % len(colors)]
            row = tk.Frame(self.status_body, bg=c["card"])
            row.pack(fill="x", pady=3)
            tk.Label(row, text=str(value), bg=c["card"], fg=c["text"],
                     font=mono(9, "semibold")).pack(side="left")
            tk.Label(row, text=f"{value / total * 100:.0f}%", bg=c["card"],
                     fg=c["muted"], font=fa(7, "regular")).pack(side="left", padx=6)

            bar_host = tk.Frame(row, bg=c.get("surface_alt", c["bg"]), height=8)
            bar_host.pack(side="right", fill="x", expand=True, padx=(6, 8))
            bar_host.pack_propagate(False)
            fill = tk.Frame(bar_host, bg=color)
            fill.place(relx=1.0, rely=0, relwidth=max(.04, value / total),
                       relheight=1, anchor="ne")
            tk.Label(row, text=label, bg=c["card"], fg=c["text"], anchor="e",
                     font=fa(8, "regular")).pack(side="right")

        if not data:
            tk.Label(self.status_body, text="هنوز پروژه‌ای ثبت نشده است", bg=c["card"],
                     fg=c["muted"], font=fa(9, "regular")).pack(pady=10)

    # -------------------------------------------------------------- income
    def _schedule_income_refresh(self):
        if self._destroyed or self._income_refresh_job is not None:
            return
        try:
            self._income_refresh_job = self.after(self.REFRESH_MS, self._on_income_timer)
        except tk.TclError:
            self._income_refresh_job = None

    def _on_income_timer(self):
        self._income_refresh_job = None
        if not self._destroyed:
            self._start_income_refresh()
            self._schedule_income_refresh()

    def _start_income_refresh(self):
        if self._destroyed or (self._income_thread and self._income_thread.is_alive()):
            return

        def load():
            try:
                from electrocalc.auth import security
                security.set_actor(getattr(self.app, "current_user", None))
                try:
                    result = get_financial_dashboard()
                finally:
                    security.clear_actor()
                self._income_results.put((True, result))
            except Exception as exc:
                self._income_results.put((False, str(exc)))

        self._income_thread = threading.Thread(target=load, name="income-dashboard",
                                               daemon=True)
        self._income_thread.start()
        self._poll_income_result()

    def _poll_income_result(self):
        self._income_poll_job = None
        if self._destroyed:
            return
        try:
            success, result = self._income_results.get_nowait()
        except queue.Empty:
            if self._income_thread and self._income_thread.is_alive():
                self._income_poll_job = self.after(100, self._poll_income_result)
            return
        self._income_thread = None
        if not success:
            print(f"Income chart refresh failed: {result}")
            for chart in self.income_charts.values():
                chart.set_series([], [], animate=False)
            return
        for key, card in self.revenue_cards.items():
            summary = result["summary"][key]
            card.set_values(summary["invoiced"], summary["received"])
        for key, chart in self.income_charts.items():
            payload = result.get(key) or {}
            labels = payload.get("labels", [])
            invoiced = payload.get("invoiced", [])
            received = payload.get("received", [])
            chart.set_series(
                labels,
                [
                    {"name": "فاکتور‌شده", "values": invoiced,
                     "color": self.colors["info"]},
                    {"name": "وصول‌شده", "values": received,
                     "color": self.colors["success"]},
                ],
                animate=False,
            )

    def _on_destroy(self, event):
        if event.widget is not self:
            return
        self._destroyed = True
        for attr in ("_income_refresh_job", "_income_poll_job",
                     "_stats_poll_job"):
            job = getattr(self, attr, None)
            if job:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, attr, None)

    # -------------------------------------------------------------- charts
    def _draw_line_chart(self, values):
        labels = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه",
                  "چهارشنبه", "پنجشنبه", "جمعه"]
        self.line_chart.set_series(
            labels,
            [{"name": "ساعت کار", "values": values,
              "color": self.colors["accent"], "area": True}],
            animate=False,
        )

    def _draw_pie_chart(self, status_counts):
        data = [
            (project_status_fa(label), value)
            for label, value in status_counts
        ]
        self.pie_chart.set_donut(data, center_label="پروژه", animate=False)

    def _draw_expenses_donut(self, expenses_projects):
        self.donut_chart.set_donut(
            expenses_projects[:6], center_label="هزینه", animate=False)

    def _draw_hbars(self, hours_engineers):
        data = hours_engineers[:6]
        self.hbars_chart.set_series(
            [name for name, _ in data],
            [{"name": "ساعت", "values": [value for _, value in data],
              "color": self.colors["info"]}],
            animate=False,
        )

    def _draw_vbars(self, expenses_projects):
        data = expenses_projects[:6]
        self.vbars_chart.set_series(
            [label for label, _ in data],
            [{"name": "هزینه", "values": [value for _, value in data],
              "color": self.colors["warning"]}],
            animate=False,
        )

    # ------------------------------------------------------------- exports
    def export_excel(self):
        try:
            from electrocalc.core import export
            stats = db_stats.get_summary()
            hours = db_stats.hours_per_engineer()
            statuses = db_stats.project_status_counts()
            expenses = db_stats.expenses_per_project()
            headers = ["شاخص", "مقدار"]
            rows = [("تعداد پروژه‌ها", stats["projects"]),
                    ("تعداد کاربران", stats["users"]),
                    ("مجموع ساعات کار", f"{stats['total_hours']:,.2f}"),
                    ("مجموع هزینه‌ها (تومان)", f"{stats['total_expenses']:,.0f}"),
                    ("مجموع مصالح (تومان)", f"{stats['total_materials']:,.0f}"),
                    ("در انتظار تأیید",
                     stats["pending_reports"] + stats["pending_expenses"]),
                    ("—", "—"), ("ساعات کار مهندسان", "—")]
            rows.extend((f"  {name}", f"{value:,.2f} ساعت") for name, value in hours)
            rows.extend([("—", "—"), ("وضعیت پروژه‌ها", "—")])
            rows.extend(
                (f"  {project_status_fa(name)}", value)
                for name, value in statuses
            )
            rows.extend([("—", "—"), ("هزینه هر پروژه (تومان)", "—")])
            rows.extend((f"  {name}", f"{value:,.0f}") for name, value in expenses)
            path = export.export_to_excel(headers, rows, title="داشبورد مدیریتی")
            messagebox.showinfo("موفق", f"ذخیره شد:\n{path}")
            try:
                os.startfile(str(Path(path).parent))
            except Exception:
                pass
        except Exception as exc:
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطا", str(exc))

    def export_pdf_pro(self):
        try:
            from electrocalc.core import report_builder
            path = report_builder.build_dashboard_pdf()
            messagebox.showinfo("موفق", f"ذخیره شد:\n{path}")
            try:
                os.startfile(path)
            except Exception:
                pass
        except Exception as exc:
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطا", str(exc))
