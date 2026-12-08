"""تنظیمات، تم‌ها، پشتیبان‌گیری، همگام‌سازی شبکه LAN، بروزرسانی، مدیریت کاربران و لاگ حسابرسی."""

from pathlib import Path
import threading
from kivy.clock import Clock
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
from core.audit import list_audit_logs
from core.backup import create_backup, list_backups, restore_backup
from core.health import check_integrity, vacuum_database
from core.lan_sync import sync_with_lan_server
from core.settings import THEMES, get_all_settings, set_setting
from electrocalc.core.zoom import DEFAULT_ZOOM, ZOOM_STEP, zoom_percent
from views.users_screen import UsersPanel
from core.updater import check_for_updates
from rtl import rtl


class TabItem(MDBoxLayout, MDTabsBase):
    pass


class SystemPanel(MDBoxLayout):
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

        self._build_settings_tab()
        self._build_themes_tab()
        self._build_backup_tab()
        self._build_health_tab()
        self._build_sync_tab()
        self._build_users_tab()
        self._build_audit_tab()

    def refresh(self):
        self._refresh_action_permissions()
        self._refresh_backups()
        self._refresh_health()
        self.users_panel.refresh()
        self._refresh_audit()
        self._refresh_sync_state()

    def _allowed(self, permission):
        from kivy.app import App
        app = App.get_running_app()
        return bool(
            app
            and hasattr(app, "has_permission")
            and app.has_permission(permission)
        )

    def _refresh_action_permissions(self):
        settings_allowed = self._allowed("settings.manage")
        for field in (
            getattr(self, "set_cos", None),
            getattr(self, "set_v1", None),
            getattr(self, "set_v3", None),
            getattr(self, "set_eff", None),
        ):
            if field is not None:
                field.disabled = not settings_allowed
        if hasattr(self, "settings_save_button"):
            self.settings_save_button.disabled = not settings_allowed

        personal_settings = (
            self._allowed("settings.personal") or settings_allowed
        )
        for button in getattr(self, "theme_buttons", ()):
            button.disabled = not personal_settings
        if hasattr(self, "backup_create_button"):
            self.backup_create_button.disabled = not self._allowed(
                "backup.create"
            )
        if hasattr(self, "health_vacuum_button"):
            self.health_vacuum_button.disabled = not self._allowed(
                "database.manage"
            )

    # ------------------------------------------------------------------
    # 1) تنظیمات عمومی
    # ------------------------------------------------------------------
    def _build_settings_tab(self):
        tab = TabItem(title=rtl("تنظیمات"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("تنظیمات پیش‌فرض محاسبات و برنامه"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))
        zoom_row = MDBoxLayout(
            orientation="horizontal",
            spacing="6dp",
            size_hint_y=None,
            height="48dp",
        )
        zoom_row.add_widget(MDFlatButton(
            text="-",
            on_release=lambda *_args: self._adjust_zoom(-ZOOM_STEP),
        ))
        self.zoom_value_label = MDLabel(
            text="100%",
            font_name="Vazirmatn",
            halign="center",
        )
        zoom_row.add_widget(self.zoom_value_label)
        zoom_row.add_widget(MDFlatButton(
            text="+",
            on_release=lambda *_args: self._adjust_zoom(ZOOM_STEP),
        ))
        zoom_row.add_widget(MDFlatButton(
            text=rtl("بازنشانی"),
            on_release=self._reset_zoom,
        ))
        box.add_widget(zoom_row)
        self.update_zoom_display()

        self.set_cos = MDTextField(text="0.85", hint_text=rtl("ضریب توان پیش‌فرض (cos φ)"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        self.set_v1 = MDTextField(text="220", hint_text=rtl("ولتاژ تک‌فاز (V)"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        self.set_v3 = MDTextField(text="380", hint_text=rtl("ولتاژ سه‌فاز (V)"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        self.set_eff = MDTextField(text="0.90", hint_text=rtl("بازده موتور پیش‌فرض (η)"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")

        box.add_widget(self.set_cos)
        box.add_widget(self.set_v1)
        box.add_widget(self.set_v3)
        box.add_widget(self.set_eff)

        self.settings_save_button = MDRaisedButton(text=rtl("ذخیره تنظیمات"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", md_bg_color=self.colors.get("accent"), on_release=self._save_settings)
        box.add_widget(self.settings_save_button)

        self.set_res_label = MDLabel(text="", font_name="Vazirmatn", font_style="Caption", halign="center", size_hint_y=None, height="30dp")
        box.add_widget(self.set_res_label)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _adjust_zoom(self, amount):
        from kivy.app import App
        app = App.get_running_app()
        if app is not None:
            app.adjust_zoom(amount)

    def _reset_zoom(self, *_args):
        from kivy.app import App
        app = App.get_running_app()
        if app is not None:
            app.reset_zoom()

    def update_zoom_display(self):
        if not hasattr(self, "zoom_value_label"):
            return
        from kivy.app import App
        app = App.get_running_app()
        self.zoom_value_label.text = (
            f"{zoom_percent(getattr(app, 'zoom_scale', DEFAULT_ZOOM))}%"
        )

    def _save_settings(self, *_args):
        if not self._allowed("settings.manage"):
            self.set_res_label.text = rtl("مجوز مدیریت تنظیمات را ندارید.")
            return
        try:
            with database.get_connection() as conn:
                set_setting(conn, "default_cos_phi", self.set_cos.text)
                set_setting(conn, "default_voltage", self.set_v1.text)
                set_setting(conn, "default_voltage_3ph", self.set_v3.text)
                set_setting(conn, "default_efficiency", self.set_eff.text)
            self.set_res_label.text = rtl("تنظیمات با موفقیت ذخیره شدند.")
        except Exception as exc:
            self.set_res_label.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 2) پوسته و تم ۱۴ گانه
    # ------------------------------------------------------------------
    def _build_themes_tab(self):
        tab = TabItem(title=rtl("تم‌ها"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="8dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl(f"انتخاب از {len(THEMES)} پوسته"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))

        self.theme_buttons = []
        for key, info in THEMES.items():
            btn = MDRaisedButton(
                text=rtl(info["name"]),
                font_name="Vazirmatn",
                size_hint=(1, None), height="46dp",
                md_bg_color=info["accent"],
                on_release=lambda _b, k=key: self._apply_theme(k)
            )
            box.add_widget(btn)
            self.theme_buttons.append(btn)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _apply_theme(self, theme_key):
        if not (
            self._allowed("settings.personal")
            or self._allowed("settings.manage")
        ):
            self.set_res_label.text = rtl("مجوز تغییر پوسته را ندارید.")
            return
        if theme_key not in THEMES:
            self.set_res_label.text = rtl("پوسته انتخاب‌شده معتبر نیست.")
            return
        try:
            with database.get_connection() as conn:
                set_setting(conn, "app_theme", theme_key)
            from kivy.app import App
            app = App.get_running_app()
            if app and hasattr(app, "apply_theme"):
                app.apply_theme(theme_key)
            self.set_res_label.text = rtl(
                f"پوسته «{THEMES[theme_key]['name']}» اعمال شد."
            )
        except Exception as exc:
            self.set_res_label.text = rtl(f"خطا در اعمال پوسته: {exc}")

    # ------------------------------------------------------------------
    # 3) پشتیبان‌گیری
    # ------------------------------------------------------------------
    def _build_backup_tab(self):
        tab = TabItem(title=rtl("پشتیبان"))
        box = MDBoxLayout(orientation="vertical", spacing="8dp", padding="12dp")

        self.backup_create_button = MDRaisedButton(
            text=rtl("+ ساخت پشتیبان ZIP جدید"),
            font_name="Vazirmatn",
            size_hint=(1, None),
            height="44dp",
            md_bg_color=self.colors.get("accent"),
            on_release=self._do_create_backup,
        )
        box.add_widget(self.backup_create_button)
        self.backup_status = MDLabel(
            text="",
            font_name="Vazirmatn",
            halign="center",
            size_hint_y=None,
            height="36dp",
        )
        box.add_widget(self.backup_status)

        scroll = ScrollView(bar_width="0dp")
        self.backup_list = MDList()
        scroll.add_widget(self.backup_list)
        box.add_widget(scroll)
        self.backup_create_button.disabled = not self._allowed("backup.create")

        tab.add_widget(box)
        self.tabs.add_widget(tab)

    def _refresh_backups(self):
        self.backup_list.clear_widgets()
        if not self._allowed("backup.view"):
            self.backup_list.add_widget(
                TwoLineIconListItem(text=rtl("مجوز مشاهده پشتیبان‌ها را ندارید."))
            )
            return
        from kivy.app import App
        app = App.get_running_app()
        bdir = Path(app.user_data_dir) / "backups" if app else Path(".")
        try:
            backups = list_backups(bdir)
            can_restore = self._allowed("backup.restore")
            if not backups:
                self.backup_list.add_widget(TwoLineIconListItem(text=rtl("پشتیبانی یافت نشد.")))
            for b in backups:
                item = TwoLineIconListItem(
                    text=rtl(b["name"]),
                    secondary_text=rtl(f"حجم: {b['size_str']} | تاریخ: {b['created_at'][:16].replace('T', ' ')}"),
                    on_release=(
                        lambda *_args, backup=b: self._confirm_restore_backup(backup)
                    ),
                )
                item.add_widget(IconLeftWidget(icon="zip-box-outline"))
                item.disabled = not can_restore
                self.backup_list.add_widget(item)
        except Exception as exc:
            self.backup_status.text = rtl(f"خطا در خواندن فهرست پشتیبان‌ها: {exc}")

    def _do_create_backup(self, *_args):
        from kivy.app import App
        app = App.get_running_app()
        if not self._allowed("backup.create"):
            self.backup_status.text = rtl("مجوز ایجاد پشتیبان را ندارید.")
            return
        if not app:
            self.backup_status.text = rtl("محیط ذخیره‌سازی برنامه در دسترس نیست.")
            return
        db_path = database.get_database_path()
        bdir = Path(app.user_data_dir) / "backups"
        try:
            path = create_backup(
                db_path, bdir, description="پشتیبان دستی از نسخه موبایل"
            )
            self.backup_status.text = rtl(f"پشتیبان ساخته شد: {Path(path).name}")
            self._refresh_backups()
        except Exception as exc:
            self.backup_status.text = rtl(f"خطا در ساخت پشتیبان: {exc}")

    def _confirm_restore_backup(self, backup):
        if not self._allowed("backup.restore"):
            self.backup_status.text = rtl("مجوز بازیابی پشتیبان را ندارید.")
            return

        holder = {}

        def restore(*_args):
            try:
                from kivy.app import App
                app = App.get_running_app()
                backup_dir = (
                    Path(app.user_data_dir) / "backups"
                    if app
                    else Path(".")
                )
                restore_backup(
                    Path(backup["path"]),
                    database.get_database_path(),
                    backup_dir,
                )
                database.initialize_database()
                self.backup_status.text = rtl(
                    f"پشتیبان بازیابی شد: {backup['name']}"
                )
                self.refresh()
            except Exception as exc:
                self.backup_status.text = rtl(f"خطا در بازیابی پشتیبان: {exc}")
            finally:
                holder["dialog"].dismiss()

        holder["dialog"] = MDDialog(
            title=rtl("بازیابی پشتیبان"),
            text=rtl(
                f"دیتابیس فعلی با «{backup['name']}» جایگزین می‌شود. "
                "پیش از بازیابی یک پشتیبان ایمنی ساخته خواهد شد."
            ),
            buttons=[
                MDFlatButton(
                    text=rtl("انصراف"),
                    font_name="Vazirmatn",
                    on_release=lambda *_args: holder["dialog"].dismiss(),
                ),
                MDRaisedButton(
                    text=rtl("بازیابی"),
                    font_name="Vazirmatn",
                    md_bg_color=self.colors.get("danger"),
                    on_release=restore,
                ),
            ],
        )
        holder["dialog"].open()

    # ------------------------------------------------------------------
    # 4) سلامت دیتابیس
    # ------------------------------------------------------------------
    def _build_health_tab(self):
        tab = TabItem(title=rtl("سلامت"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="14dp", padding="16dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        self.health_label = MDLabel(text=rtl("در حال بررسی سلامت..."), font_name="Vazirmatn", font_style="Subtitle1", size_hint_y=None, height="60dp")
        box.add_widget(self.health_label)

        self.health_vacuum_button = MDRaisedButton(text=rtl("فشرده‌سازی دیتابیس (VACUUM)"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", md_bg_color=self.colors.get("accent"), on_release=self._do_vacuum)
        box.add_widget(self.health_vacuum_button)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _refresh_health(self):
        if not self._allowed("database.health"):
            self.health_label.text = rtl("مجوز مشاهده سلامت دیتابیس را ندارید.")
            return
        try:
            db_p = database.get_database_path()
            res = check_integrity(db_p)
            self.health_label.text = rtl(f"وضعیت: {res.get('message')}\nحجم دیتابیس: {res.get('size_str')} | تعداد جداول: {res.get('tables_count')}")
        except Exception as exc:
            self.health_label.text = rtl(f"خطا در بررسی سلامت دیتابیس: {exc}")

    def _do_vacuum(self, *_args):
        if not self._allowed("database.manage"):
            self.health_label.text = rtl("مجوز مدیریت دیتابیس را ندارید.")
            return
        try:
            db_p = database.get_database_path()
            vacuum_database(db_p)
            self._refresh_health()
        except Exception as exc:
            self.health_label.text = rtl(f"خطا در فشرده‌سازی دیتابیس: {exc}")

    # ------------------------------------------------------------------
    # 5) همگام‌سازی LAN
    # ------------------------------------------------------------------
    def _build_sync_tab(self):
        tab = TabItem(title=rtl("شبکه LAN"))
        box = MDBoxLayout(
            orientation="vertical",
            spacing="12dp",
            padding="14dp",
            size_hint=(1, 1),
        )

        box.add_widget(
            MDLabel(
                text=rtl(
                    "برای تبادل پروژه‌ها، گزارش‌ها و ساعات کار، ابتدا "
                    "آدرس سرور HTTPS ویندوز را وارد کنید.\n"
                    "همهٔ ارتباط‌ها با TLS 1.2 یا بالاتر رمزنگاری و گواهی "
                    "سرور اعتبارسنجی می‌شود؛ آدرس‌های HTTP پذیرفته "
                    "نمی‌شوند.\n"
                    "برای CA خصوصی، فایل lan_sync_ca.pem را در پوشهٔ دادهٔ "
                    "برنامه قرار دهید."
                ),
                font_name="Vazirmatn",
                font_style="Subtitle1",
                halign="right",
                size_hint_y=None,
                height="140dp",
            )
        )
        self.sync_res = MDLabel(
            text="",
            font_name="Vazirmatn",
            font_style="Caption",
            halign="center",
            size_hint_y=None,
            height="40dp",
        )
        box.add_widget(self.sync_res)
        self.sync_button = MDRaisedButton(
            text=rtl("همگام‌سازی با سرور واردشده"),
            font_name="Vazirmatn",
            size_hint=(1, None),
            height="48dp",
            md_bg_color=self.colors.get("accent"),
            on_release=self._do_sync,
        )
        box.add_widget(self.sync_button)
        tab.add_widget(box)
        self.tabs.add_widget(tab)
        self._syncing = False
        self._refresh_sync_state()

    def _do_sync(self, *_args):
        from kivy.app import App

        app = App.get_running_app()
        if self._syncing:
            return
        if not app or not app.online or not app.current_token:
            self.sync_res.text = rtl("برای همگام‌سازی ابتدا به سرور وارد شوید.")
            return
        if not app.has_permission("sync.manage"):
            self.sync_res.text = rtl("مجوز مدیریت همگام‌سازی را ندارید.")
            return

        self._syncing = True
        self._refresh_sync_state()
        self.sync_res.text = rtl("همگام‌سازی در حال اجراست…")
        server = app.current_server
        token = app.current_token
        username = app.current_user.get("username", "")
        sync_permissions = {
            permission
            for permission in (
                "sync.manage",
                "projects.view",
                "projects.edit",
                "reports.view",
                "reports.approve",
                "timesheets.view",
                "timesheets.approve",
            )
            if app.has_permission(permission)
        }

        def worker():
            try:
                result = sync_with_lan_server(
                    server, token, username, sync_permissions
                )
                error = None
            except Exception as exc:
                result = None
                error = str(exc)
            Clock.schedule_once(
                lambda _dt: self._finish_sync(result, error), 0
            )

        threading.Thread(
            target=worker, name="android-lan-sync", daemon=True
        ).start()

    def _refresh_sync_state(self):
        from kivy.app import App

        app = App.get_running_app()
        can_sync = bool(
            app
            and getattr(app, "online", False)
            and getattr(app, "current_token", "")
            and app.has_permission("sync.manage")
        )
        self.sync_button.disabled = not can_sync or self._syncing

    def _finish_sync(self, result, error):
        self._syncing = False
        self._refresh_sync_state()
        if error:
            self.sync_res.text = rtl("همگام‌سازی ناموفق بود: {}".format(error))
        else:
            self.sync_res.text = rtl(result["message"])

    # ------------------------------------------------------------------
    # 6) مدیریت کاربران (ویژه مدیران)
    # ------------------------------------------------------------------
    def _build_users_tab(self):
        tab = TabItem(title=rtl("کاربران"))
        self.users_panel = UsersPanel()
        tab.add_widget(self.users_panel)
        self.tabs.add_widget(tab)

    # ------------------------------------------------------------------
    # 7) لاگ حسابرسی (Audit Log)
    # ------------------------------------------------------------------
    def _build_audit_tab(self):
        tab = TabItem(title=rtl("لاگ سیستم"))
        scroll = ScrollView(bar_width="0dp")
        self.audit_list = MDList()
        scroll.add_widget(self.audit_list)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _refresh_audit(self):
        self.audit_list.clear_widgets()
        if not self._allowed("audit.view"):
            self.audit_list.add_widget(
                TwoLineIconListItem(text=rtl("مجوز مشاهده لاگ سیستم را ندارید."))
            )
            return
        try:
            with database.get_connection() as conn:
                logs = list_audit_logs(conn, limit=50)
                if not logs:
                    self.audit_list.add_widget(TwoLineIconListItem(text=rtl("لاگی وجود ندارد.")))
                for lg in logs:
                    li = TwoLineIconListItem(
                        text=rtl(f"[{lg.get('action')}] {lg.get('username') or 'سیستم'}: {lg.get('description') or ''}"),
                        secondary_text=rtl(f"تاریخ: {lg.get('created_at')[:16].replace('T', ' ')}"),
                    )
                    li.add_widget(IconLeftWidget(icon="shield-text-outline"))
                    self.audit_list.add_widget(li)
        except Exception as exc:
            self.audit_list.add_widget(
                TwoLineIconListItem(
                    text=rtl(f"خطا در خواندن لاگ سیستم: {exc}")
                )
            )
