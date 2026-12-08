"""تب تقویم کارگاه — تقویم شمسی با رویدادها."""

import tkinter as tk
from tkinter import ttk
from datetime import datetime, timedelta

import jdatetime

from electrocalc.core import calendar_logic as cal
from electrocalc.ui.font_system import fa
from electrocalc.ui.premium_components import PageHeader, SurfaceCard, family_of


class CalendarTab(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=app.palette["bg"])
        self.app = app
        self.palette = app.palette
        self.current_user = dict(app.current_user) if app.current_user else {}

        today = cal.get_today_jalali()
        self.jy = today.year
        self.jm = today.month

        self.events = {}
        self.day_buttons = {}

        self._build_ui()
        self._refresh()

    # ====================================================
    # UI
    # ====================================================
    def _build_ui(self):
        p = self.palette
        family = family_of(p)

        header = PageHeader(
            self, p,
            title="تقویم کارگاه",
            subtitle="رویدادها، فعالیت‌ها و مناسبت‌های ماه",
            eyebrow="برنامه‌ریزی زمانی",
        )
        header.pack(fill="x", pady=(0, 12))

        nav = tk.Frame(self, bg=p["bg"])
        nav.pack(fill="x", pady=(0, 12))

        tk.Button(
            nav, text="ماه بعد", bg="#06b6d4", fg="white",
            font=fa(10, "semibold"), relief="flat",
            padx=15, pady=6, cursor="hand2",
            command=self._next_month,
        ).pack(side="left", padx=5)

        self.month_lbl = tk.Label(
            nav, text="", bg=p["bg"], fg=p["accent"],
            font=fa(15, "bold"))
        self.month_lbl.pack(side="left", padx=20)

        tk.Button(
            nav, text="ماه قبل", bg="#06b6d4", fg="white",
            font=fa(10, "semibold"), relief="flat",
            padx=15, pady=6, cursor="hand2",
            command=self._prev_month,
        ).pack(side="left", padx=5)

        tk.Button(
            nav, text="📅  امروز", bg="#10b981", fg="white",
            font=fa(10, "semibold"), relief="flat",
            padx=15, pady=6, cursor="hand2",
            command=self._goto_today,
        ).pack(side="left", padx=(20, 5))

        body = tk.Frame(self, bg=p["bg"])
        body.pack(fill="both", expand=True)

        cal_card = SurfaceCard(
            body, p, title="تقویم ماه",
            subtitle="روزهای دارای رویداد با نشانگر مشخص شده‌اند",
        )
        cal_card.pack(side="right", fill="both", expand=True, padx=(0, 6))

        detail_card = SurfaceCard(
            body, p, title="رویدادهای روز",
            subtitle="برای مشاهده‌ی جزئیات، یک روز را انتخاب کنید",
        )
        detail_card.pack(side="left", fill="both", expand=True, padx=(6, 0))

        self.weekdays_frame = tk.Frame(cal_card.body, bg=p["card"])
        self.weekdays_frame.pack(fill="x")
        self.grid_frame = tk.Frame(cal_card.body, bg=p["card"])
        self.grid_frame.pack(fill="both", expand=True, pady=5)

        self.detail_date_lbl = tk.Label(
            detail_card.body, text="یه روز انتخاب کن",
            bg=p["card"], fg=p["accent"],
            font=fa(12, "semibold"))
        self.detail_date_lbl.pack(pady=5)

        list_container = tk.Frame(detail_card.body, bg=p["card"])
        list_container.pack(fill="both", expand=True)

        self.detail_canvas = tk.Canvas(
            list_container, bg=p["card"], highlightthickness=0)
        detail_sb = ttk.Scrollbar(list_container, orient="vertical",
                                 command=self.detail_canvas.yview)
        self.detail_canvas.configure(yscrollcommand=detail_sb.set)

        detail_sb.pack(side="left", fill="y")
        self.detail_canvas.pack(side="right", fill="both", expand=True)

        self.detail_inner = tk.Frame(self.detail_canvas, bg=p["card"])
        self._detail_window = self.detail_canvas.create_window(
            (0, 0), window=self.detail_inner, anchor="nw")

        self.detail_inner.bind(
            "<Configure>",
            lambda e: self.detail_canvas.configure(
                scrollregion=self.detail_canvas.bbox("all")))
        self.detail_canvas.bind(
            "<Configure>",
            lambda e: self.detail_canvas.itemconfigure(
                self._detail_window, width=e.width))

    # ====================================================
    # ناوبری ماه
    # ====================================================
    def _prev_month(self):
        if self.jm == 1:
            self.jm = 12
            self.jy -= 1
        else:
            self.jm -= 1
        self._refresh()

    def _next_month(self):
        if self.jm == 12:
            self.jm = 1
            self.jy += 1
        else:
            self.jm += 1
        self._refresh()

    def _goto_today(self):
        today = cal.get_today_jalali()
        self.jy = today.year
        self.jm = today.month
        self._refresh()

    # ====================================================
    # بازسازی
    # ====================================================
    def _refresh(self):
        month_name = cal.get_month_name(self.jm)
        self.month_lbl.config(text=f"{month_name}  {self.jy}")

        self.events = cal.get_month_events(self.jy, self.jm)
        self._build_weekdays()
        self._build_grid()

    def _build_weekdays(self):
        p = self.palette
        family = family_of(p)
        for w in self.weekdays_frame.winfo_children():
            w.destroy()

        names = cal.get_weekday_names()
        for i, name in enumerate(names):
            color = p["danger"] if i == 6 else p["accent"]
            tk.Label(
                self.weekdays_frame, text=name,
                bg=p["card"], fg=color,
                font=fa(10, "semibold"),
                width=10,
            ).grid(row=0, column=i, padx=1, pady=5)

    def _build_grid(self):
        p = self.palette
        for w in self.grid_frame.winfo_children():
            w.destroy()
        self.day_buttons = {}

        days, first_weekday = cal.get_month_days(self.jy, self.jm)
        today = cal.get_today_jalali()

        for i in range(6):
            self.grid_frame.rowconfigure(i, weight=1)
        for j in range(7):
            self.grid_frame.columnconfigure(j, weight=1)

        row = 0
        col = first_weekday

        for _ in range(first_weekday):
            tk.Label(self.grid_frame, text="", bg=p["card"]).grid(
                row=0, column=_, padx=1, pady=1, sticky="nsew")

        for day in range(1, days + 1):
            j_date = jdatetime.date(self.jy, self.jm, day)
            g_date = j_date.togregorian().strftime("%Y-%m-%d")

            has_events = g_date in self.events
            is_today = (day == today.day
                        and self.jm == today.month
                        and self.jy == today.year)
            is_friday = (col == 6)

            if is_today:
                bg_color = "#7c3aed"
                fg_color = "white"
            elif has_events:
                bg_color = "#fef3c7"
                fg_color = "#92400e"
            else:
                bg_color = "white"
                fg_color = "#ef4444" if is_friday else "#1f2937"

            text = str(day)
            if has_events:
                event_count = len(self.events[g_date])
                text = f"{day}\n●{event_count}"

            btn = tk.Button(
                self.grid_frame, text=text,
                bg=bg_color, fg=fg_color,
                font=fa(10, "semibold" if is_today else "regular"),
                relief="solid", bd=1, cursor="hand2",
                command=lambda d=day, g=g_date: self._select_day(d, g),
            )
            btn.grid(row=row, column=col, padx=1, pady=1, sticky="nsew")
            self.day_buttons[(self.jy, self.jm, day)] = btn

            col += 1
            if col > 6:
                col = 0
                row += 1

    # ====================================================
    # انتخاب روز
    # ====================================================
    def _select_day(self, day, g_date):
        p = self.palette
        family = family_of(p)
        j_date = jdatetime.date(self.jy, self.jm, day)
        weekday_names = cal.get_weekday_names()
        weekday = weekday_names[j_date.weekday()]
        self.detail_date_lbl.config(
            text=f"{weekday}  {day}  {cal.get_month_name(self.jm)}  {self.jy}")

        for w in self.detail_inner.winfo_children():
            w.destroy()

        events = cal.get_day_events(g_date)

        if not events:
            tk.Label(
                self.detail_inner, text="هیچ رویدادی برای این روز ثبت نشده است",
                bg=p["card"], fg=p["muted"],
                font=fa(10, "regular"), pady=20,
            ).pack()
            return

        for ev in events:
            card = tk.Frame(self.detail_inner, bg=p["card"],
                            highlightthickness=1,
                            highlightbackground=p["border"])
            card.pack(fill="x", pady=4, padx=2)

            color_bar = tk.Frame(card, bg=ev["color"], width=4)
            color_bar.pack(side="right", fill="y")

            content = tk.Frame(card, bg=p["card"])
            content.pack(side="right", fill="both", expand=True,
                         padx=10, pady=7)

            tk.Label(content, text=ev["type"],
                     bg=p["card"], fg=ev["color"],
                     font=fa(9, "semibold"),
                     anchor="e").pack(anchor="e")

            tk.Label(content, text=ev["title"],
                     bg=p["card"], fg=p["text"],
                     font=fa(11, "semibold"),
                     anchor="e").pack(anchor="e")

            if ev.get("desc"):
                tk.Label(content, text=ev["desc"],
                         bg=p["card"], fg=p["muted"],
                         font=fa(9, "regular"),
                         anchor="e", wraplength=280,
                         justify="right").pack(anchor="e")

            if ev.get("extra"):
                tk.Label(content, text=ev["extra"],
                         bg=p["card"], fg=p["muted"],
                         font=fa(9, "regular"),
                         anchor="e").pack(anchor="e")
