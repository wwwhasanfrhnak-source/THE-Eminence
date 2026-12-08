"""تب خانه — میزکار خوش‌آمد و نمای سریع وضعیت."""

import tkinter as tk
from datetime import datetime

from electrocalc.ui.font_system import fa, mono
from electrocalc.config import constants as C
from electrocalc.core import dashboard as db_stats
from electrocalc.ui.premium_components import (
    KpiCard,
    PageHeader,
    SurfaceCard,
    family_of,
    money_text,
)


class HomeTab(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=app.palette["bg"])
        self.app = app
        self.palette = app.palette
        self._kpi_cards = {}
        self.build_ui()

    def _current_user_name(self):
        if not self.app.current_user:
            return "کاربر"
        return (self.app.current_user.get("full_name")
                or self.app.current_user.get("username") or "کاربر")

    def _role_name(self):
        role = (self.app.current_user or {}).get("role", "")
        return {"admin": "مدیر سیستم", "engineer": "مهندس",
                "viewer": "ناظر"}.get(role, "کاربر")

    def build_ui(self):
        p = self.palette
        family = family_of(p)

        header = PageHeader(
            self, p,
            title=f"خوش آمدید، {self._current_user_name()}",
            subtitle="میزکار یکپارچه‌ی محاسبات برق، پروژه‌ها و مالی",
            eyebrow=datetime.now().strftime("%Y-%m-%d"),
        )
        header.pack(fill="x", pady=(0, 16))

        kpi_grid = tk.Frame(self, bg=p["bg"])
        kpi_grid.pack(fill="x", pady=(0, 16))
        for column in range(4):
            kpi_grid.columnconfigure(column, weight=1)

        entries = [
            ("projects", "پروژه‌ها", "ثبت‌شده در سامانه", "◫", p["info"]),
            ("hours", "ساعت کار", "مجموع ثبت‌شده", "◷", p["success"]),
            ("pending", "در انتظار تأیید", "گزارش و هزینه", "◌", p["warning"]),
            ("expenses", "هزینه‌ها", "مجموع هزینه", "▽", p["danger"]),
        ]
        for column, (key, title, caption, icon, accent) in enumerate(entries):
            card = KpiCard(kpi_grid, p, title=title, value="—",
                           caption=caption, icon=icon, accent=accent,
                           series=[0, 0])
            card.grid(row=0, column=column, sticky="nsew",
                      padx=(0 if column == 3 else 6, 0))
            self._kpi_cards[key] = card

        self._load_stats()

        panels = tk.Frame(self, bg=p["bg"])
        panels.pack(fill="both", expand=True)
        panels.columnconfigure(0, weight=1)
        panels.columnconfigure(1, weight=1)
        panels.rowconfigure(0, weight=1)

        guide = SurfaceCard(
            panels, p, title="مسیر پیشنهادی شروع",
            subtitle="چهار گام برای استفاده‌ی روزمره از میزکار",
        )
        guide.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        steps = [
            ("۱", "ثبت پروژه", "پروژه‌ها را با وضعیت و اطلاعات پایه ایجاد کنید."),
            ("۲", "ثبت فعالیت", "ساعات کار، هزینه‌ها و مصالح را به پروژه متصل کنید."),
            ("۳", "پایش مالی", "درآمد، هزینه و سود را در تب مالی پروژه ببینید."),
            ("۴", "خروجی و گزارش", "فاکتور، PDF و Excel را از همان صفحه بگیرید."),
        ]
        for number, title, note in steps:
            row = tk.Frame(guide.body, bg=p["card"])
            row.pack(fill="x", pady=5)
            chip = tk.Frame(row, bg=p.get("accent_soft", p["active_bg"]),
                            width=30, height=30)
            chip.pack(side="right")
            chip.pack_propagate(False)
            tk.Label(chip, text=number, bg=chip["bg"], fg=p["accent"],
                     font=fa(10, "semibold")).place(relx=.5, rely=.5,
                                                      anchor="center")
            text = tk.Frame(row, bg=p["card"])
            text.pack(side="right", fill="x", expand=True, padx=(9, 0))
            tk.Label(text, text=title, bg=p["card"], fg=p["text"],
                     anchor="e", font=fa(9, "semibold")).pack(anchor="e")
            tk.Label(text, text=note, bg=p["card"], fg=p["muted"],
                     anchor="e", font=fa(8, "regular")).pack(anchor="e")

        status = SurfaceCard(
            panels, p, title="وضعیت میزکار",
            subtitle="اطلاعات نسخه و نشست جاری",
        )
        status.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        rows = [
            ("نسخه برنامه", C.APP_VERSION),
            ("نقش کاربر", self._role_name()),
            ("زبان", "فارسی"),
            ("پوسته فعال", self.app.current_theme),
        ]
        for label, value in rows:
            row = tk.Frame(status.body, bg=p["card"])
            row.pack(fill="x", pady=4)
            tk.Label(row, text=str(value), bg=p["card"], fg=p["text"],
                     anchor="w", font=fa(9, "semibold")).pack(side="left")
            tk.Label(row, text=label, bg=p["card"], fg=p["muted"],
                     anchor="e", font=fa(9, "regular")).pack(side="right")

        note = tk.Frame(status.body, bg=p.get("surface_alt", p["bg"]))
        note.pack(fill="x", pady=(10, 0))
        tk.Label(
            note,
            text="همه‌ی اعداد این صفحه از پایگاه داده‌ی همین نشست خوانده می‌شوند.",
            bg=note["bg"], fg=p["muted"], anchor="e",
            font=fa(8, "regular"), justify="right",
        ).pack(fill="x", padx=10, pady=8)

    def _load_stats(self):
        try:
            stats = db_stats.get_summary()
        except Exception:
            stats = {"projects": 0, "total_hours": 0, "total_expenses": 0,
                     "pending_reports": 0, "pending_expenses": 0}

        pending = stats.get("pending_reports", 0) + stats.get("pending_expenses", 0)
        self._kpi_cards["projects"].set_value(
            f"{stats.get('projects', 0):,}", "پروژه ثبت‌شده")
        self._kpi_cards["hours"].set_value(
            f"{stats.get('total_hours', 0):,.0f}", "ساعت ثبت‌شده")
        self._kpi_cards["pending"].set_value(
            f"{pending:,}", "مورد در انتظار")
        self._kpi_cards["expenses"].set_value(
            money_text(stats.get("total_expenses", 0)), "مجموع هزینه")
