"""جستجوی سراسری، مرکز اعلان‌ها و پروفایل کاربری."""

from kivy.uix.scrollview import ScrollView
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDFlatButton, MDRaisedButton
from kivymd.uix.card import MDCard
from core.zoom import ZoomDialog as MDDialog
from kivymd.uix.label import MDLabel
from kivymd.uix.list import MDList, TwoLineIconListItem, IconLeftWidget
from kivymd.uix.screen import MDScreen
from kivymd.uix.tab import MDTabsBase, MDTabs
from kivymd.uix.textfield import MDTextField

import database
from core.notifications import list_notifications, mark_notifications_read, clear_notifications
from rtl import rtl


class TabItem(MDBoxLayout, MDTabsBase):
    pass


class GlobalToolsPanel(MDBoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", **kwargs)
        from kivy.app import App
        app = App.get_running_app()
        self.colors = getattr(app, "colors", {})
        self.current_user = getattr(app, "current_user", {}) or {}

        self.tabs = MDTabs(
            background_color=self.colors.get("card", (1, 1, 1, 1)),
            text_color_active=self.colors.get("accent", (0.22, 0.40, 0.91, 1)),
            indicator_color=self.colors.get("accent", (0.22, 0.40, 0.91, 1)),
            tab_hint_x=True,
        )
        self.add_widget(self.tabs)

        self._build_search_tab()
        self._build_notifications_tab()
        self._build_profile_tab()

    def refresh(self):
        self._refresh_notifications()
        self._refresh_profile()

    # ------------------------------------------------------------------
    # 1) جستجوی سراسری
    # ------------------------------------------------------------------
    def _build_search_tab(self):
        tab = TabItem(title=rtl("جستجو"))
        box = MDBoxLayout(orientation="vertical", spacing="10dp", padding="12dp")

        self.search_field = MDTextField(
            hint_text=rtl("عبارت مورد نظر برای جستجو در تمام بخش‌ها..."),
            mode="rectangle", font_name="Vazirmatn",
            icon_left="magnify",
            size_hint_y=None, height="54dp"
        )
        self.search_field.bind(on_text_validate=self._do_global_search)
        box.add_widget(self.search_field)

        btn_search = MDRaisedButton(text=rtl("جستجو"), font_name="Vazirmatn", size_hint=(1, None), height="44dp", md_bg_color=self.colors.get("accent"), on_release=self._do_global_search)
        box.add_widget(btn_search)

        scroll = ScrollView(bar_width="0dp")
        self.search_results_list = MDList()
        scroll.add_widget(self.search_results_list)
        box.add_widget(scroll)

        tab.add_widget(box)
        self.tabs.add_widget(tab)

    def _do_global_search(self, *_args):
        self.search_results_list.clear_widgets()
        query = self.search_field.text.strip()
        if not query:
            return

        term = f"%{query}%"
        try:
            with database.get_connection() as conn:
                # Projects
                projs = conn.execute("SELECT name, customer FROM projects WHERE name LIKE ? OR customer LIKE ?", (term, term)).fetchall()
                for p in projs:
                    li = TwoLineIconListItem(text=rtl(f"پروژه: {p['name']}"), secondary_text=rtl(f"مشتری: {p['customer']}"))
                    li.add_widget(IconLeftWidget(icon="briefcase-outline"))
                    self.search_results_list.add_widget(li)

                # Customers
                custs = conn.execute("SELECT name, company FROM customers WHERE name LIKE ? OR company LIKE ?", (term, term)).fetchall()
                for c in custs:
                    li = TwoLineIconListItem(text=rtl(f"مشتری: {c['name']}"), secondary_text=rtl(f"شرکت: {c['company']}"))
                    li.add_widget(IconLeftWidget(icon="account-group-outline"))
                    self.search_results_list.add_widget(li)

                # Warehouse
                witems = conn.execute("SELECT name, code FROM warehouse WHERE name LIKE ? OR code LIKE ?", (term, term)).fetchall()
                for w in witems:
                    li = TwoLineIconListItem(text=rtl(f"انبار: {w['name']}"), secondary_text=rtl(f"کد: {w['code']}"))
                    li.add_widget(IconLeftWidget(icon="package-variant-closed"))
                    self.search_results_list.add_widget(li)

                if len(self.search_results_list.children) == 0:
                    self.search_results_list.add_widget(TwoLineIconListItem(text=rtl("نتیجه‌ای یافت نشد.")))
        except Exception:
            pass

    # ------------------------------------------------------------------
    # 2) مرکز اعلان‌ها
    # ------------------------------------------------------------------
    def _build_notifications_tab(self):
        tab = TabItem(title=rtl("اعلان‌ها"))
        box = MDBoxLayout(orientation="vertical", spacing="8dp", padding="12dp")

        row = MDBoxLayout(spacing="10dp", size_hint_y=None, height="44dp")
        row.add_widget(MDRaisedButton(text=rtl("علامت‌گذاری همه به عنوان خوانده‌شده"), font_name="Vazirmatn", size_hint=(0.6, 1), md_bg_color=self.colors.get("accent"), on_release=self._mark_all_read))
        row.add_widget(MDRaisedButton(text=rtl("پاک‌سازی"), font_name="Vazirmatn", size_hint=(0.4, 1), md_bg_color=self.colors.get("danger", (0.86, 0.20, 0.25, 1)), on_release=self._clear_all_notifs))
        box.add_widget(row)

        scroll = ScrollView(bar_width="0dp")
        self.notif_list = MDList()
        scroll.add_widget(self.notif_list)
        box.add_widget(scroll)

        tab.add_widget(box)
        self.tabs.add_widget(tab)

    def _refresh_notifications(self):
        self.notif_list.clear_widgets()
        uname = self.current_user.get("username", "")
        try:
            with database.get_connection() as conn:
                notifs = list_notifications(conn, uname)
                if not notifs:
                    self.notif_list.add_widget(TwoLineIconListItem(text=rtl("اعلانی وجود ندارد.")))
                for n in notifs:
                    status = "" if n["is_read"] else " 🟢 (جدید)"
                    li = TwoLineIconListItem(
                        text=rtl(f"{n['title']}{status}"),
                        secondary_text=rtl(n["message"] or ""),
                    )
                    li.add_widget(IconLeftWidget(icon="bell-outline" if n["is_read"] else "bell-ring-outline"))
                    self.notif_list.add_widget(li)
        except Exception:
            pass

    def _mark_all_read(self, *_args):
        uname = self.current_user.get("username", "")
        try:
            with database.get_connection() as conn:
                mark_notifications_read(conn, uname)
            self._refresh_notifications()
        except Exception:
            pass

    def _clear_all_notifs(self, *_args):
        uname = self.current_user.get("username", "")
        try:
            with database.get_connection() as conn:
                clear_notifications(conn, uname)
            self._refresh_notifications()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # 3) پروفایل کاربر
    # ------------------------------------------------------------------
    def _build_profile_tab(self):
        tab = TabItem(title=rtl("پروفایل"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="14dp", padding="16dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        card = MDCard(
            orientation="vertical",
            size_hint=(1, None),
            height="260dp",
            padding="16dp",
            spacing="10dp",
            radius=[16, 16, 16, 16],
            elevation=0,
            md_bg_color=self.colors.get("card", (1, 1, 1, 1)),
        )
        self.prof_name_label = MDLabel(text=rtl("نام: -"), font_name="Vazirmatn", font_style="H6", halign="right", size_hint_y=None, height="32dp")
        self.prof_uname_label = MDLabel(text=rtl("نام کاربری: -"), font_name="Vazirmatn", font_style="Subtitle1", size_hint_y=None, height="28dp")
        self.prof_role_label = MDLabel(text=rtl("نقش: -"), font_name="Vazirmatn", font_style="Subtitle1", size_hint_y=None, height="28dp")
        self.prof_phone_label = MDLabel(text=rtl("تلفن: -"), font_name="Vazirmatn", font_style="Subtitle1", size_hint_y=None, height="28dp")

        card.add_widget(self.prof_name_label)
        card.add_widget(self.prof_uname_label)
        card.add_widget(self.prof_role_label)
        card.add_widget(self.prof_phone_label)

        btn_chg_pwd = MDRaisedButton(text=rtl("تغییر رمز عبور"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", md_bg_color=self.colors.get("accent"), on_release=self._dialog_change_password)
        card.add_widget(btn_chg_pwd)

        box.add_widget(card)
        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _refresh_profile(self):
        uname = self.current_user.get("username", "")
        try:
            with database.get_connection() as conn:
                u = conn.execute("SELECT * FROM users WHERE username = ?", (uname,)).fetchone()
                if u:
                    self.prof_name_label.text = rtl(f"نام: {u['full_name'] or u['username']}")
                    self.prof_uname_label.text = rtl(f"نام کاربری: {u['username']}")
                    self.prof_role_label.text = rtl(f"نقش: {u['role']}")
                    self.prof_phone_label.text = rtl(f"تلفن: {u['phone'] or 'ثبت نشده'}")
        except Exception:
            pass

    def _dialog_change_password(self, *_args):
        pwd_f = MDTextField(hint_text=rtl("رمز عبور جدید"), mode="rectangle", password=True, font_name="Vazirmatn", size_hint_y=None, height="54dp")
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="70dp")
        content.add_widget(pwd_f)

        holder = {}
        def save(*_a):
            p = pwd_f.text.strip()
            if len(p) >= 6:
                import bcrypt
                h = bcrypt.hashpw(p.encode("utf-8"), bcrypt.gensalt()).decode("ascii")
                uname = self.current_user.get("username", "")
                with database.get_connection() as conn:
                    conn.execute("UPDATE users SET password_hash = ? WHERE username = ?", (h, uname))
                    conn.commit()
            holder["d"].dismiss()

        dialog = MDDialog(
            title=rtl("تغییر رمز عبور شخصی"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("ثبت رمز جدید"), font_name="Vazirmatn", md_bg_color=self.colors.get("accent"), on_release=save),
            ]
        )
        holder["d"] = dialog
        dialog.open()
