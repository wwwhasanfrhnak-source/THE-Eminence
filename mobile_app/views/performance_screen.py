"""ارزیابی عملکرد مهندسین، کارکرد، تسک‌های تکمیل‌شده و خروجی گزارش عملکرد."""

from kivy.uix.scrollview import ScrollView
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.list import MDList, TwoLineIconListItem, IconLeftWidget

import database
from rtl import rtl


class PerformancePanel(MDBoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", spacing="12dp", padding="14dp", **kwargs)
        from kivy.app import App
        app = App.get_running_app()
        self.colors = getattr(app, "colors", {})
        self.current_user = getattr(app, "current_user", {}) or {}

        header = MDLabel(
            text=rtl("کارنامه عملکرد مهندسین و پرسنل"),
            font_name="Vazirmatn", font_style="H6", halign="right",
            theme_text_color="Custom", text_color=self.colors.get("text"),
            size_hint_y=None, height="36dp"
        )
        self.add_widget(header)

        scroll = ScrollView(bar_width="0dp")
        self.perf_list = MDList()
        scroll.add_widget(self.perf_list)
        self.add_widget(scroll)

    def refresh(self):
        self.perf_list.clear_widgets()
        try:
            with database.get_connection() as conn:
                users = conn.execute("SELECT username, full_name, role FROM users WHERE active = 1").fetchall()
                for u in users:
                    uname = u["username"]
                    name = u["full_name"] or uname

                    # Hours logged
                    hours = conn.execute("SELECT COALESCE(SUM(hours), 0) FROM timesheets WHERE username = ?", (uname,)).fetchone()[0]
                    # Tasks completed
                    tasks_done = conn.execute("SELECT COUNT(*) FROM tasks WHERE assigned_to = ? AND status = 'completed'", (uname,)).fetchone()[0]
                    # Reports submitted
                    reports_count = conn.execute("SELECT COUNT(*) FROM reports WHERE author = ?", (uname,)).fetchone()[0]

                    score = min(100, int(hours * 2 + tasks_done * 10 + reports_count * 5))

                    card_item = TwoLineIconListItem(
                        text=rtl(f"{name} (@{uname}) — امتیاز: {score}/100"),
                        secondary_text=rtl(f"ساعات کار: {hours:.1f}س | تسک‌های کامل: {tasks_done} | گزارش‌ها: {reports_count}"),
                    )
                    card_item.add_widget(IconLeftWidget(icon="account-star-outline"))
                    self.perf_list.add_widget(card_item)
        except Exception:
            pass
