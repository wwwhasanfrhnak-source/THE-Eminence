"""Users tab: User Management CRUD and permissions."""

import logging

from kivy.app import App
from kivy.clock import Clock
from kivy.uix.scrollview import ScrollView
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDFlatButton, MDRaisedButton, MDIconButton
from kivymd.uix.card import MDCard
from core.zoom import ZoomDialog as MDDialog
from kivymd.uix.label import MDLabel
from kivymd.uix.textfield import MDTextField
from kivymd.uix.selectioncontrol import MDCheckbox

import database
from rtl import rtl


ROLE_LABELS = {
    "admin": "مدیر",
    "engineer": "مهندس",
    "viewer": "بازدیدکننده",
}


class UsersPanel(MDBoxLayout):
    def __init__(self, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("spacing", "8dp")
        kwargs.setdefault("padding", ("12dp", "10dp", "12dp", "8dp"))
        kwargs.setdefault("size_hint", (1, 1))
        super().__init__(**kwargs)
        app = App.get_running_app()
        self.colors = getattr(app, "colors", {})
        self._search_event = None

        header = MDBoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height="44dp",
            spacing="8dp",
        )
        self.add_button = MDRaisedButton(
            text=rtl("کاربر جدید"),
            font_name="Vazirmatn",
            font_style="Caption",
            icon="account-plus",
            size_hint=(None, None),
            width="120dp",
            height="38dp",
            md_bg_color=self.colors.get("accent"),
            text_color=(1, 1, 1, 1),
            on_release=self._open_add_dialog,
        )
        header.add_widget(self.add_button)
        header.add_widget(
            MDIconButton(
                icon="refresh",
                theme_text_color="Custom",
                text_color=self.colors.get("accent"),
                on_release=lambda *_: self.refresh(),
            )
        )
        header.add_widget(MDLabel(text="", size_hint_x=1))
        title_box = MDBoxLayout(
            orientation="vertical",
            size_hint_x=None,
            width="150dp",
        )
        self.count_label = MDLabel(
            text=rtl("مدیریت کاربران"),
            font_name="Vazirmatn",
            font_style="Subtitle1",
            halign="right",
            theme_text_color="Custom",
            text_color=self.colors.get("text"),
            size_hint_y=None,
            height="24dp",
        )
        self.total_label = MDLabel(
            text="",
            font_name="Vazirmatn",
            font_style="Caption",
            halign="right",
            theme_text_color="Secondary",
            size_hint_y=None,
            height="18dp",
        )
        title_box.add_widget(self.count_label)
        title_box.add_widget(self.total_label)
        header.add_widget(title_box)
        self.add_widget(header)

        self.search_field = MDTextField(
            hint_text=rtl("جست‌وجوی نام یا نام کاربری"),
            icon_left="magnify",
            mode="rectangle",
            halign="right",
            font_name="Vazirmatn",
            line_color_focus=self.colors.get("accent"),
            size_hint_y=None,
            height="48dp",
        )
        self.search_field.bind(on_text=self._schedule_search)
        self.add_widget(self.search_field)

        self.scroll = ScrollView(bar_width="0dp", do_scroll_x=False)
        self.list_box = MDBoxLayout(
            orientation="vertical",
            spacing="8dp",
            size_hint_y=None,
        )
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        self.scroll.add_widget(self.list_box)
        self.add_widget(self.scroll)

        self.refresh()

    def _allowed(self, permission):
        app = App.get_running_app()
        return bool(app and app.has_permission(permission))

    def _schedule_search(self, *_args):
        if self._search_event is not None:
            self._search_event.cancel()
        self._search_event = Clock.schedule_once(
            lambda _dt: self._load(), 0.35
        )

    def refresh(self):
        if not self._allowed("users.view"):
            self.search_field.disabled = True
            self.add_button.disabled = True
            self.list_box.clear_widgets()
            self.total_label.text = ""
            self.list_box.add_widget(
                MDLabel(
                    text=rtl("دسترسی به بخش کاربران برای این حساب مجاز نیست."),
                    font_name="Vazirmatn",
                    halign="center",
                    theme_text_color="Secondary",
                )
            )
            return
        self.search_field.disabled = False
        self.add_button.disabled = not self._allowed("users.create")
        self._load()

    def _load(self):
        self.list_box.clear_widgets()
        search = self.search_field.text if self.search_field else ""
        rows = database.list_users(search)
        self.total_label.text = rtl(f"{len(rows)} کاربر")
        if not rows:
            self.list_box.add_widget(
                MDLabel(
                    text=rtl("هیچ کاربری یافت نشد."),
                    font_name="Vazirmatn",
                    halign="center",
                    theme_text_color="Secondary",
                    size_hint_y=None,
                    height="60dp",
                )
            )
            return
        for row in rows:
            self.list_box.add_widget(self._user_card(row))

    def _user_card(self, row):
        card = MDCard(
            orientation="vertical",
            size_hint_y=None,
            height="140dp",
            padding=("12dp", "8dp", "12dp", "8dp"),
            spacing="4dp",
            radius=[12, 12, 12, 12],
            elevation=0,
            md_bg_color=self.colors.get("card", (1, 1, 1, 1)),
        )
        top = MDBoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height="28dp",
        )
        username = row["username"] or ""
        full_name = row["full_name"] or username
        active = bool(row["active"]) if "active" in row.keys() else True
        superadmin = "is_superadmin" in row.keys() and bool(row["is_superadmin"])
        status = (
            row["account_status"]
            if "account_status" in row.keys() and row["account_status"]
            else ("active" if active else "disabled")
        )
        status_label = "فعال" if status == "active" else (
            "مسدود" if status == "blocked" else "غیرفعال"
        )
        status_color = (
            self.colors.get("success")
            if status == "active"
            else self.colors.get("danger")
        )

        actions_box = MDBoxLayout(spacing="4dp", size_hint_x=None, width="128dp")
        if self._allowed("users.edit") and not superadmin:
            edit_btn = MDIconButton(
                icon="account-edit-outline",
                user_font_size="18sp",
                size_hint=(None, None),
                size=("32dp", "32dp"),
                on_release=lambda *_, r=row: self._open_edit_dialog(r),
            )
            pass_btn = MDIconButton(
                icon="key-variant",
                user_font_size="18sp",
                size_hint=(None, None),
                size=("32dp", "32dp"),
                on_release=lambda *_, r=row: self._open_password_dialog(r),
            )
            actions_box.add_widget(edit_btn)
            actions_box.add_widget(pass_btn)
        if self._allowed("users.permissions") and not superadmin:
            permission_btn = MDIconButton(
                icon="shield-key-outline",
                user_font_size="18sp",
                size_hint=(None, None),
                size=("32dp", "32dp"),
                on_release=lambda *_, r=row: self._open_permissions_dialog(r),
            )
            actions_box.add_widget(permission_btn)
        if self._allowed("users.disable") and not superadmin:
            del_btn = MDIconButton(
                icon="account-cancel-outline",
                user_font_size="18sp",
                theme_text_color="Custom",
                text_color=self.colors.get("danger"),
                size_hint=(None, None),
                size=("32dp", "32dp"),
                on_release=lambda *_, r=row: self._confirm_delete_user(r),
            )
            actions_box.add_widget(del_btn)

        top.add_widget(actions_box)
        top.add_widget(
            MDLabel(
                text=rtl(status_label),
                font_name="Vazirmatn",
                font_style="Caption",
                halign="center",
                size_hint_x=None,
                width="60dp",
                theme_text_color="Custom",
                text_color=status_color,
            )
        )
        top.add_widget(
            MDLabel(
                text=rtl(str(full_name)),
                font_name="Vazirmatn",
                font_style="Subtitle2",
                halign="right",
                theme_text_color="Custom",
                text_color=self.colors.get("text"),
            )
        )
        card.add_widget(top)

        role = ROLE_LABELS.get(str(row["role"] or ""), str(row["role"] or ""))
        if superadmin:
            role = "مدیر اصلی"
        card.add_widget(
            MDLabel(
                text=rtl(f"@{username} — نقش: {role} | شغل: {row.get('job_title') or '-'}"),
                font_name="Vazirmatn",
                font_style="Caption",
                halign="right",
                theme_text_color="Secondary",
                size_hint_y=None,
                height="20dp",
            )
        )
        phone = row.get("phone") or "ثبت نشده"
        card.add_widget(
            MDLabel(
                text=rtl(f"شماره تماس: {phone}"),
                font_name="Vazirmatn",
                font_style="Caption",
                halign="right",
                theme_text_color="Secondary",
                size_hint_y=None,
                height="20dp",
            )
        )
        return card

    def _show_error(self, message):
        logging.getLogger(__name__).error(
            "User management action failed: %s", message
        )
        MDDialog(
            title=rtl("عملیات انجام نشد"),
            text=rtl(str(message)),
        ).open()

    # ------------------------------------------------------------------
    # Dialogs: Create, Edit, Password, Delete
    # ------------------------------------------------------------------
    def _open_add_dialog(self, *_args):
        if not self._allowed("users.create"):
            self._show_error("مجوز ایجاد کاربر را ندارید.")
            return
        u_f = MDTextField(hint_text=rtl("نام کاربری"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="52dp")
        p_f = MDTextField(hint_text=rtl("رمز عبور"), password=True, mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="52dp")
        n_f = MDTextField(hint_text=rtl("نام و نام خانوادگی"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="52dp")
        r_f = MDTextField(text="engineer", hint_text=rtl("نقش (admin / engineer / viewer)"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="52dp")
        ph_f = MDTextField(hint_text=rtl("شماره تماس"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="52dp")
        r_f.disabled = not self._allowed("users.permissions")

        box = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="280dp")
        box.add_widget(u_f)
        box.add_widget(p_f)
        box.add_widget(n_f)
        box.add_widget(r_f)
        box.add_widget(ph_f)

        holder = {}
        def save(*_a):
            u = u_f.text.strip()
            p = p_f.text.strip()
            if not u or not p:
                self._show_error("نام کاربری و رمز عبور الزامی است.")
                return
            role = r_f.text.strip() if self._allowed("users.permissions") else "engineer"
            app = App.get_running_app()
            actor = getattr(app, "current_user", {}) or {}
            try:
                from permissions import is_superadmin
                superadmin = role == "admin" and is_superadmin(actor)
            except Exception:
                superadmin = False
            if role == "admin" and not superadmin:
                self._show_error("فقط مدیر اصلی می‌تواند حساب مدیر اصلی بسازد.")
                return
            try:
                database.create_user(
                    u,
                    p,
                    full_name=n_f.text.strip(),
                    role=role or "engineer",
                    phone=ph_f.text.strip(),
                    is_superadmin=int(superadmin),
                )
                self.refresh()
            except Exception as exc:
                self._show_error(exc)
                return
            holder["d"].dismiss()

        dialog = MDDialog(
            title=rtl("ایجاد کاربر جدید"),
            type="custom",
            content_cls=box,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("ایجاد"), font_name="Vazirmatn", md_bg_color=self.colors.get("accent"), on_release=save),
            ]
        )
        holder["d"] = dialog
        dialog.open()
    def _open_edit_dialog(self, row):
        if not self._allowed("users.edit"):
            self._show_error("مجوز ویرایش حساب را ندارید.")
            return
        n_f = MDTextField(text=str(row.get("full_name") or ""), hint_text=rtl("نام و نام خانوادگی"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="52dp")
        r_f = MDTextField(text=str(row.get("role") or "engineer"), hint_text=rtl("نقش (admin / engineer / viewer)"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="52dp")
        r_f.disabled = not self._allowed("users.permissions")
        ph_f = MDTextField(text=str(row.get("phone") or ""), hint_text=rtl("شماره تماس"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="52dp")
        jt_f = MDTextField(text=str(row.get("job_title") or ""), hint_text=rtl("عنوان شغلی"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="52dp")

        box = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="240dp")
        box.add_widget(n_f)
        box.add_widget(r_f)
        box.add_widget(ph_f)
        box.add_widget(jt_f)

        holder = {}
        def save(*_a):
            role = (
                r_f.text.strip()
                if self._allowed("users.permissions")
                else str(row.get("role") or "engineer")
            )
            if role == "admin":
                self._show_error(
                    "تغییر حساب به مدیر اصلی از این فرم مجاز نیست."
                )
                return
            try:
                database.update_user(
                    row["id"],
                    full_name=n_f.text.strip(),
                    role=role,
                    phone=ph_f.text.strip(),
                    job_title=jt_f.text.strip(),
                )
                self.refresh()
            except Exception as exc:
                self._show_error(exc)
                return
            holder["d"].dismiss()

        dialog = MDDialog(
            title=rtl(f"ویرایش کاربر @{row['username']}"),
            type="custom",
            content_cls=box,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", md_bg_color=self.colors.get("accent"), on_release=save),
            ]
        )
        holder["d"] = dialog
        dialog.open()

    def _open_password_dialog(self, row):
        if not self._allowed("users.edit"):
            self._show_error("مجوز تغییر رمز این حساب را ندارید.")
            return
        p_f = MDTextField(hint_text=rtl("رمز عبور جدید"), password=True, mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        box = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="70dp")
        box.add_widget(p_f)

        holder = {}
        def save(*_a):
            np = p_f.text.strip()
            if not np:
                self._show_error("رمز عبور جدید الزامی است.")
                return
            try:
                database.reset_user_password(row["id"], np)
                self.refresh()
            except Exception as exc:
                self._show_error(exc)
                return
            holder["d"].dismiss()

        dialog = MDDialog(
            title=rtl(f"تغییر رمز عبور @{row['username']}"),
            type="custom",
            content_cls=box,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("تغییر رمز"), font_name="Vazirmatn", md_bg_color=self.colors.get("accent"), on_release=save),
            ]
        )
        holder["d"] = dialog
        dialog.open()

    def _open_permissions_dialog(self, row):
        if not self._allowed("users.permissions"):
            self._show_error("مجوز مدیریت دسترسی کاربران را ندارید.")
            return
        if bool(row.get("is_superadmin")):
            self._show_error("مجوزهای مدیر اصلی قابل تغییر نیست.")
            return

        from permissions import GENERAL_PERMISSIONS, SECTION_PERMISSIONS

        keys = list(GENERAL_PERMISSIONS)
        for section_keys in SECTION_PERMISSIONS.values():
            keys.extend(section_keys)
        keys.extend(
            (
                "exports.data",
                "approvals.view",
                "approvals.manage",
                "audit.view",
                "audit.manage",
                "settings.view",
                "settings.manage",
                "company.view",
                "company.edit",
                "backup.view",
                "backup.create",
                "backup.restore",
                "backup.delete",
                "database.health",
                "database.manage",
            )
        )
        keys = sorted(set(keys))
        try:
            selected = set(database.list_user_permissions(row["username"]))
        except Exception as exc:
            self._show_error(exc)
            return

        list_box = MDBoxLayout(
            orientation="vertical",
            size_hint_y=None,
            spacing="2dp",
        )
        list_box.bind(minimum_height=list_box.setter("height"))
        checkboxes = {}
        for key in keys:
            item = MDBoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height="38dp",
                spacing="8dp",
            )
            checkbox = MDCheckbox(
                active=key in selected,
                size_hint=(None, None),
                size=("36dp", "36dp"),
            )
            checkboxes[key] = checkbox
            item.add_widget(checkbox)
            item.add_widget(
                MDLabel(
                    text=rtl(key),
                    font_name="Vazirmatn",
                    halign="right",
                )
            )
            list_box.add_widget(item)

        scroll = ScrollView(size_hint=(1, None), height="360dp")
        scroll.add_widget(list_box)
        content = MDBoxLayout(
            orientation="vertical",
            size_hint=(1, None),
            height="370dp",
        )
        content.add_widget(scroll)
        holder = {}

        def save(*_args):
            grants = [
                key for key, checkbox in checkboxes.items()
                if checkbox.active
            ]
            app = App.get_running_app()
            actor = getattr(app, "current_user", {}) or {}
            try:
                database.set_user_permissions(
                    row["username"],
                    grants,
                    actor.get("username", ""),
                )
                self.refresh()
            except Exception as exc:
                self._show_error(exc)
                return
            holder["dialog"].dismiss()

        holder["dialog"] = MDDialog(
            title=rtl(f"دسترسی‌های @{row['username']}"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(
                    text=rtl("انصراف"),
                    font_name="Vazirmatn",
                    on_release=lambda *_args: holder["dialog"].dismiss(),
                ),
                MDRaisedButton(
                    text=rtl("ذخیره دسترسی‌ها"),
                    font_name="Vazirmatn",
                    md_bg_color=self.colors.get("accent"),
                    on_release=save,
                ),
            ],
        )
        holder["dialog"].open()

    def _confirm_delete_user(self, row):
        if not self._allowed("users.disable"):
            self._show_error("مجوز غیرفعال‌کردن حساب را ندارید.")
            return
        holder = {}
        def confirm(*_a):
            try:
                database.update_user(
                    row["id"],
                    full_name=row.get("full_name") or "",
                    role=row.get("role") or "engineer",
                    phone=row.get("phone") or "",
                    job_title=row.get("job_title") or "",
                    active=0,
                    account_status="disabled",
                    platform_win=row.get("platform_windows", 1),
                    platform_and=row.get("platform_android", 1),
                )
                self.refresh()
            except Exception as exc:
                self._show_error(exc)
                return
            holder["d"].dismiss()

        dialog = MDDialog(
            title=rtl("غیرفعال‌سازی کاربر"),
            text=rtl(f"آیا از غیرفعال‌سازی حساب @{row['username']} اطمینان دارید؟"),
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("غیرفعال‌سازی"), font_name="Vazirmatn", md_bg_color=self.colors.get("danger"), on_release=confirm),
            ]
        )
        holder["d"] = dialog
        dialog.open()
