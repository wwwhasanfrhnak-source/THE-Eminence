"""مدیریت انبار، کالاهای تجهیزات برق، ورود و خروج و هشدار کمبود موجودی."""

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
from rtl import rtl


class TabItem(MDBoxLayout, MDTabsBase):
    pass


class WarehousePanel(MDBoxLayout):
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

        self._build_items_tab()
        self._build_alerts_tab()

    def refresh(self):
        self._refresh_items()
        self._refresh_alerts()

    def _allowed(self, permission):
        from kivy.app import App
        app = App.get_running_app()
        return bool(
            app
            and hasattr(app, "has_permission")
            and app.has_permission(permission)
        )

    def _show_error(self, message):
        self.status_label.text = rtl(f"خطا: {message}")

    # ------------------------------------------------------------------
    # 1) لیست کالاها و ورود/خروج
    # ------------------------------------------------------------------
    def _build_items_tab(self):
        tab = TabItem(title=rtl("موجودی انبار"))
        box = MDBoxLayout(orientation="vertical", spacing="8dp", padding="12dp")

        self.add_button = MDRaisedButton(text=rtl("+ تعریف کالای جدید"), font_name="Vazirmatn", size_hint=(1, None), height="44dp", md_bg_color=self.colors.get("accent"), on_release=self._dialog_new_item)
        self.add_button.disabled = not self._allowed("warehouse.create")
        box.add_widget(self.add_button)

        self.status_label = MDLabel(
            text="",
            font_name="Vazirmatn",
            halign="center",
            size_hint_y=None,
            height="32dp",
        )
        box.add_widget(self.status_label)

        scroll = ScrollView(bar_width="0dp")
        self.items_list = MDList()
        scroll.add_widget(self.items_list)
        box.add_widget(scroll)

        tab.add_widget(box)
        self.tabs.add_widget(tab)

    def _refresh_items(self):
        self.items_list.clear_widgets()
        try:
            items = database.list_warehouse_items(limit=100)
            if not items:
                self.items_list.add_widget(TwoLineIconListItem(text=rtl("هیچ کالایی در انبار ثبت نشده است.")))
            for item in items:
                is_low = item["quantity"] <= item["min_quantity"]
                status = " ⚠️ (کمبود موجودی)" if is_low else ""
                li = TwoLineIconListItem(
                    text=rtl(f"{item['name']} [کد: {item.get('code') or '-'}]"),
                    secondary_text=rtl(f"موجودی: {item['quantity']} {item['unit']} | حداقل: {item['min_quantity']}{status}"),
                    on_release=(
                        lambda *_args, row=item: self._dialog_item_options(row)
                    ),
                )
                icon = "alert-circle" if is_low else "package-variant-closed"
                li.add_widget(IconLeftWidget(icon=icon))
                self.items_list.add_widget(li)
        except Exception as exc:
            self.status_label.text = rtl(f"خطا در خواندن موجودی: {exc}")

    def _dialog_new_item(self, *_args):
        if not self._allowed("warehouse.create"):
            self._show_error("مجوز ثبت کالای انبار را ندارید.")
            return
        code_f = MDTextField(hint_text=rtl("کد کالا"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        name_f = MDTextField(hint_text=rtl("نام کالا"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        qty_f = MDTextField(text="10", hint_text=rtl("موجودی اولیه"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        min_f = MDTextField(text="5", hint_text=rtl("حداقل موجودی هشدار"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")

        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="240dp")
        content.add_widget(code_f)
        content.add_widget(name_f)
        content.add_widget(qty_f)
        content.add_widget(min_f)

        holder = {}
        def save(*_a):
            n = name_f.text.strip()
            c = code_f.text.strip()
            if not n:
                self._show_error("نام کالا الزامی است.")
                return
            try:
                database.create_warehouse_item(
                    c,
                    n,
                    quantity=float(qty_f.text or 0),
                    min_quantity=float(min_f.text or 0),
                )
                self.refresh()
            except Exception as exc:
                self._show_error(exc)
                return
            holder["d"].dismiss()

        dialog = MDDialog(
            title=rtl("تعریف کالای انبار"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", md_bg_color=self.colors.get("accent"), on_release=save),
            ]
        )
        holder["d"] = dialog
        dialog.open()

    def _dialog_item_options(self, item):
        buttons = []
        if self._allowed("warehouse.stock_in"):
            buttons.append(
                MDRaisedButton(
                    text=rtl("ثبت ورود"),
                    font_name="Vazirmatn",
                    md_bg_color=self.colors.get("success"),
                    on_release=lambda *_args: self._open_stock_dialog(item, "in"),
                )
            )
        if self._allowed("warehouse.stock_out"):
            buttons.append(
                MDRaisedButton(
                    text=rtl("ثبت خروج"),
                    font_name="Vazirmatn",
                    md_bg_color=self.colors.get("warning"),
                    on_release=lambda *_args: self._open_stock_dialog(item, "out"),
                )
            )
        if self._allowed("warehouse.edit"):
            buttons.append(
                MDFlatButton(
                    text=rtl("ویرایش"),
                    font_name="Vazirmatn",
                    on_release=lambda *_args: self._open_edit_item(item),
                )
            )
        if self._allowed("warehouse.delete"):
            buttons.append(
                MDFlatButton(
                    text=rtl("حذف"),
                    font_name="Vazirmatn",
                    text_color=self.colors.get("danger"),
                    on_release=lambda *_args: self._confirm_delete_item(item),
                )
            )
        buttons.append(
            MDFlatButton(
                text=rtl("بستن"),
                font_name="Vazirmatn",
                on_release=lambda *_args: self._item_dialog.dismiss(),
            )
        )
        self._item_dialog = MDDialog(
            title=rtl(item["name"]),
            text=rtl(
                "موجودی: {} {} | حداقل: {}".format(
                    item["quantity"], item["unit"], item["min_quantity"]
                )
            ),
            buttons=buttons,
        )
        self._item_dialog.open()

    def _open_stock_dialog(self, item, trans_type):
        permission = (
            "warehouse.stock_in" if trans_type == "in" else "warehouse.stock_out"
        )
        if not self._allowed(permission):
            self._show_error("مجوز ثبت این گردش انبار را ندارید.")
            return
        if hasattr(self, "_item_dialog") and self._item_dialog:
            self._item_dialog.dismiss()

        qty_field = MDTextField(
            hint_text=rtl("تعداد"),
            input_filter="float",
            mode="rectangle",
            font_name="Vazirmatn",
            size_hint_y=None,
            height="54dp",
        )
        price_field = MDTextField(
            hint_text=rtl("قیمت واحد"),
            input_filter="float",
            mode="rectangle",
            font_name="Vazirmatn",
            size_hint_y=None,
            height="54dp",
        )
        note_field = MDTextField(
            hint_text=rtl("توضیحات"),
            mode="rectangle",
            font_name="Vazirmatn",
            size_hint_y=None,
            height="54dp",
        )
        content = MDBoxLayout(
            orientation="vertical",
            spacing="8dp",
            size_hint_y=None,
            height="190dp",
        )
        content.add_widget(qty_field)
        content.add_widget(price_field)
        content.add_widget(note_field)
        holder = {}

        def save(*_args):
            try:
                database.record_stock_transaction(
                    item["id"],
                    trans_type,
                    float(qty_field.text),
                    unit_price=float(price_field.text or 0),
                    note=note_field.text.strip(),
                    created_by=self.current_user.get("username", ""),
                )
                self.status_label.text = rtl("گردش انبار ثبت شد.")
                self.refresh()
            except Exception as exc:
                self._show_error(exc)
                return
            holder["dialog"].dismiss()

        holder["dialog"] = MDDialog(
            title=rtl("ثبت ورود کالا" if trans_type == "in" else "ثبت خروج کالا"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(
                    text=rtl("انصراف"),
                    font_name="Vazirmatn",
                    on_release=lambda *_args: holder["dialog"].dismiss(),
                ),
                MDRaisedButton(
                    text=rtl("ثبت"),
                    font_name="Vazirmatn",
                    md_bg_color=self.colors.get("accent"),
                    on_release=save,
                ),
            ],
        )
        holder["dialog"].open()

    def _open_edit_item(self, item):
        if not self._allowed("warehouse.edit"):
            self._show_error("مجوز ویرایش کالای انبار را ندارید.")
            return
        if hasattr(self, "_item_dialog") and self._item_dialog:
            self._item_dialog.dismiss()

        fields = {}
        values = (
            ("code", "کد کالا", item.get("code") or ""),
            ("name", "نام کالا", item.get("name") or ""),
            ("category", "دسته‌بندی", item.get("category") or ""),
            ("unit", "واحد", item.get("unit") or "عدد"),
            ("min_quantity", "حداقل موجودی", str(item.get("min_quantity") or 0)),
            ("purchase_price", "قیمت خرید", str(item.get("purchase_price") or 0)),
            ("sale_price", "قیمت فروش", str(item.get("sale_price") or 0)),
            ("location", "محل نگهداری", item.get("location") or ""),
        )
        content = MDBoxLayout(
            orientation="vertical",
            spacing="6dp",
            size_hint_y=None,
            height="360dp",
        )
        for key, label, value in values:
            field = MDTextField(
                text=str(value),
                hint_text=rtl(label),
                input_filter="float" if key.endswith("price") or key == "min_quantity" else None,
                mode="rectangle",
                font_name="Vazirmatn",
                size_hint_y=None,
                height="42dp",
            )
            fields[key] = field
            content.add_widget(field)
        holder = {}

        def save(*_args):
            try:
                database.update_warehouse_item(
                    item["id"],
                    fields["code"].text.strip(),
                    fields["name"].text.strip(),
                    category=fields["category"].text.strip(),
                    unit=fields["unit"].text.strip() or "عدد",
                    quantity=float(item["quantity"]),
                    min_quantity=float(fields["min_quantity"].text or 0),
                    purchase_price=float(fields["purchase_price"].text or 0),
                    sale_price=float(fields["sale_price"].text or 0),
                    location=fields["location"].text.strip(),
                )
                self.status_label.text = rtl("اطلاعات کالا به‌روزرسانی شد.")
                self.refresh()
            except Exception as exc:
                self._show_error(exc)
                return
            holder["dialog"].dismiss()

        holder["dialog"] = MDDialog(
            title=rtl("ویرایش کالای انبار"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(
                    text=rtl("انصراف"),
                    font_name="Vazirmatn",
                    on_release=lambda *_args: holder["dialog"].dismiss(),
                ),
                MDRaisedButton(
                    text=rtl("ذخیره"),
                    font_name="Vazirmatn",
                    md_bg_color=self.colors.get("accent"),
                    on_release=save,
                ),
            ],
        )
        holder["dialog"].open()

    def _confirm_delete_item(self, item):
        if not self._allowed("warehouse.delete"):
            self._show_error("مجوز حذف کالای انبار را ندارید.")
            return
        if hasattr(self, "_item_dialog") and self._item_dialog:
            self._item_dialog.dismiss()
        holder = {}

        def delete(*_args):
            try:
                database.delete_warehouse_item(item["id"])
                self.status_label.text = rtl("کالا حذف شد.")
                self.refresh()
            except Exception as exc:
                self._show_error(exc)
                return
            holder["dialog"].dismiss()

        holder["dialog"] = MDDialog(
            title=rtl("حذف کالا"),
            text=rtl(
                "کالا فقط در صورت نداشتن گردش انبار حذف می‌شود. "
                "آیا ادامه می‌دهید؟"
            ),
            buttons=[
                MDFlatButton(
                    text=rtl("انصراف"),
                    font_name="Vazirmatn",
                    on_release=lambda *_args: holder["dialog"].dismiss(),
                ),
                MDRaisedButton(
                    text=rtl("حذف"),
                    font_name="Vazirmatn",
                    md_bg_color=self.colors.get("danger"),
                    on_release=delete,
                ),
            ],
        )
        holder["dialog"].open()

    # ------------------------------------------------------------------
    # 2) هشدارهای کمبود موجودی
    # ------------------------------------------------------------------
    def _build_alerts_tab(self):
        tab = TabItem(title=rtl("هشدارهای کمبود"))
        scroll = ScrollView(bar_width="0dp")
        self.alerts_list = MDList()
        scroll.add_widget(self.alerts_list)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _refresh_alerts(self):
        self.alerts_list.clear_widgets()
        try:
            with database.get_connection() as conn:
                low_items = conn.execute("SELECT * FROM warehouse WHERE quantity <= min_quantity").fetchall()
                if not low_items:
                    self.alerts_list.add_widget(TwoLineIconListItem(text=rtl("تمام کالاها موجودی کافی دارند.")))
                for item in low_items:
                    li = TwoLineIconListItem(
                        text=rtl(f"⚠️ {item['name']} (کد: {item['code']})"),
                        secondary_text=rtl(f"موجودی فعلی: {item['quantity']} | حداقل نیاز: {item['min_quantity']}"),
                    )
                    li.add_widget(IconLeftWidget(icon="alert-octagon-outline"))
                    self.alerts_list.add_widget(li)
        except Exception as exc:
            self.alerts_list.add_widget(
                TwoLineIconListItem(text=rtl(f"خطا در خواندن هشدارها: {exc}"))
            )
