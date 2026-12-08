"""مدیریت مالی پروژه‌ها، فاکتورهای فروش، مشتریان و نمودار روند درآمد."""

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


class FinancePanel(MDBoxLayout):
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

        self._build_finance_summary_tab()
        self._build_invoices_tab()
        self._build_customers_tab()
        self._build_payroll_tab()

    def refresh(self):
        self._refresh_finance_summary()
        self._refresh_invoices()
        self._refresh_customers()
        self._refresh_payroll()

    def _allowed(self, permission):
        from kivy.app import App
        app = App.get_running_app()
        return bool(
            app
            and hasattr(app, "has_permission")
            and app.has_permission(permission)
        )

    def _show_error(self, error):
        dialog = MDDialog(
            title=rtl("خطا"),
            text=rtl(str(error)),
            buttons=[
                MDFlatButton(
                    text=rtl("بستن"),
                    font_name="Vazirmatn",
                    on_release=lambda *_: dialog.dismiss(),
                )
            ],
        )
        dialog.open()

    # ------------------------------------------------------------------
    # 1) خلاصه مالی پروژه
    # ------------------------------------------------------------------
    def _build_finance_summary_tab(self):
        tab = TabItem(title=rtl("خلاصه مالی"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="14dp", padding="16dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        self.fin_card = MDCard(
            orientation="vertical",
            size_hint=(1, None),
            height="180dp",
            padding="16dp",
            spacing="8dp",
            radius=[16, 16, 16, 16],
            elevation=0,
            md_bg_color=self.colors.get("card", (1, 1, 1, 1)),
        )
        self.fin_card.add_widget(MDLabel(text=rtl("وضعیت درآمد و هزینه کل"), font_name="Vazirmatn", font_style="H6", halign="right", size_hint_y=None, height="30dp"))
        self.fin_income_label = MDLabel(text=rtl("درآمد کل فاکتورها: 0 تومان"), font_name="Vazirmatn", font_style="Subtitle1", size_hint_y=None, height="28dp")
        self.fin_expense_label = MDLabel(text=rtl("هزینه‌های ثبت‌شده: 0 تومان"), font_name="Vazirmatn", font_style="Subtitle1", size_hint_y=None, height="28dp")
        self.fin_profit_label = MDLabel(text=rtl("سود خالص: 0 تومان"), font_name="Vazirmatn", font_style="H6", theme_text_color="Custom", text_color=self.colors.get("accent"), size_hint_y=None, height="36dp")

        self.fin_card.add_widget(self.fin_income_label)
        self.fin_card.add_widget(self.fin_expense_label)
        self.fin_card.add_widget(self.fin_profit_label)
        box.add_widget(self.fin_card)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _refresh_finance_summary(self):
        try:
            with database.get_connection() as conn:
                inc = conn.execute("SELECT COALESCE(SUM(total), 0) FROM invoices WHERE status != 'لغوشده'").fetchone()[0]
                exp = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE status = 'approved'").fetchone()[0]
                profit = inc - exp
                self.fin_income_label.text = rtl(f"درآمد کل فاکتورها: {inc:,.0f} تومان")
                self.fin_expense_label.text = rtl(f"هزینه‌های تاییدشده: {exp:,.0f} تومان")
                self.fin_profit_label.text = rtl(f"سود خالص: {profit:,.0f} تومان")
        except Exception as exc:
            self.fin_income_label.text = rtl("خطا در خواندن خلاصه مالی")
            self._show_error(exc)

    # ------------------------------------------------------------------
    # 2) فاکتورهای فروش
    # ------------------------------------------------------------------
    def _build_invoices_tab(self):
        tab = TabItem(title=rtl("فاکتورها"))
        box = MDBoxLayout(orientation="vertical", spacing="8dp", padding="12dp")

        btn_new = MDRaisedButton(text=rtl("+ صدور فاکتور جدید"), font_name="Vazirmatn", size_hint=(1, None), height="44dp", md_bg_color=self.colors.get("accent"), disabled=not self._allowed("invoices.create"), on_release=self._dialog_new_invoice)
        box.add_widget(btn_new)

        scroll = ScrollView(bar_width="0dp")
        self.invoices_list = MDList()
        scroll.add_widget(self.invoices_list)
        box.add_widget(scroll)

        tab.add_widget(box)
        self.tabs.add_widget(tab)

    def _refresh_invoices(self):
        self.invoices_list.clear_widgets()
        try:
            invs = database.list_invoices(limit=50)
            if not invs:
                self.invoices_list.add_widget(TwoLineIconListItem(text=rtl("فاکتوری ثبت نشده است.")))
            for inv in invs:
                item = TwoLineIconListItem(
                    text=rtl(f"فاکتور {inv['number']} — {inv['total']:,.0f} تومان"),
                    secondary_text=rtl(f"تاریخ: {inv['issue_date']} | وضعیت: {inv['status']}"),
                    on_release=lambda *_, r=inv: self._dialog_invoice_options(r)
                )
                item.add_widget(IconLeftWidget(icon="receipt-text-outline"))
                self.invoices_list.add_widget(item)
        except Exception as exc:
            self.invoices_list.add_widget(
                TwoLineIconListItem(text=rtl(f"خطا در بارگذاری فاکتورها: {exc}"))
            )

    def _dialog_new_invoice(self, *_args):
        if not self._allowed("invoices.create"):
            return
        num_f = MDTextField(hint_text=rtl("شماره فاکتور"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        total_f = MDTextField(hint_text=rtl("مبلغ کل (تومان)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="130dp")
        content.add_widget(num_f)
        content.add_widget(total_f)

        holder = {}
        def save(*_a):
            n = num_f.text.strip()
            try:
                if not n:
                    raise ValueError("شماره فاکتور الزامی است.")
                tot = float(total_f.text or 0)
                if tot < 0:
                    raise ValueError("مبلغ فاکتور نمی‌تواند منفی باشد.")
                today = database._now().split("T")[0]
                database.create_invoice(n, issue_date=today, subtotal=tot, total=tot, status="پیش‌نویس", created_by=self.current_user.get("username", ""))
                self._refresh_invoices()
                self._refresh_finance_summary()
                holder["d"].dismiss()
            except Exception as exc:
                self._show_error(exc)

        dialog = MDDialog(
            title=rtl("صدور فاکتور جدید"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", md_bg_color=self.colors.get("accent"), on_release=save),
            ]
        )
        holder["d"] = dialog
        dialog.open()

    def _dialog_invoice_options(self, inv):
        holder = {}
        def do_delete(*_a):
            if not self._allowed("invoices.delete"):
                return
            try:
                database.delete_invoice(inv["id"])
                self._refresh_invoices()
                self._refresh_finance_summary()
                holder["d"].dismiss()
            except Exception as exc:
                self._show_error(exc)

        def do_export_pdf(*_a):
            if not self._allowed("invoices.export"):
                return
            try:
                from core.export import export_to_pdf
                headers = ["شماره فاکتور", "تاریخ", "مبلغ کل", "وضعیت"]
                rows = [[inv["number"], inv["issue_date"], f"{inv['total']:,.0f} تومان", inv["status"]]]
                export_to_pdf(f"فاکتور فروش {inv['number']}", headers, rows, filename_prefix=f"invoice_{inv['number']}")
                holder["d"].dismiss()
            except Exception as exc:
                self._show_error(exc)

        buttons = [
            MDFlatButton(text=rtl("بستن"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
        ]
        if self._allowed("invoices.export"):
            buttons.insert(0, MDFlatButton(text=rtl("خروجی PDF"), font_name="Vazirmatn", on_release=do_export_pdf))
        if self._allowed("invoices.delete"):
            buttons.insert(0, MDRaisedButton(text=rtl("حذف فاکتور"), font_name="Vazirmatn", md_bg_color=self.colors.get("danger"), on_release=do_delete))
        dialog = MDDialog(
            title=rtl(f"مدیریت فاکتور {inv['number']}"),
            text=rtl(f"مبلغ کل: {inv['total']:,.0f} تومان | وضعیت: {inv['status']}"),
            buttons=buttons
        )
        holder["d"] = dialog
        dialog.open()

    # ------------------------------------------------------------------
    # 3) مشتریان
    # ------------------------------------------------------------------
    def _build_customers_tab(self):
        tab = TabItem(title=rtl("مشتریان"))
        box = MDBoxLayout(orientation="vertical", spacing="8dp", padding="12dp")

        btn_new = MDRaisedButton(text=rtl("+ افزودن مشتری جدید"), font_name="Vazirmatn", size_hint=(1, None), height="44dp", md_bg_color=self.colors.get("accent"), disabled=not self._allowed("customers.create"), on_release=self._dialog_new_customer)
        box.add_widget(btn_new)

        scroll = ScrollView(bar_width="0dp")
        self.customers_list = MDList()
        scroll.add_widget(self.customers_list)
        box.add_widget(scroll)

        tab.add_widget(box)
        self.tabs.add_widget(tab)

    def _refresh_customers(self):
        self.customers_list.clear_widgets()
        try:
            custs = database.list_customers(limit=50)
            if not custs:
                self.customers_list.add_widget(TwoLineIconListItem(text=rtl("مشتری ثبت نشده است.")))
            for c in custs:
                item = TwoLineIconListItem(
                    text=rtl(f"{c['name']} ({c.get('company') or 'شخصی'})"),
                    secondary_text=rtl(f"تلفن: {c.get('phone') or c.get('mobile') or 'نامشخص'}"),
                    on_release=lambda *_, r=c: self._dialog_customer_options(r)
                )
                item.add_widget(IconLeftWidget(icon="account-group-outline"))
                self.customers_list.add_widget(item)
        except Exception as exc:
            self.customers_list.add_widget(
                TwoLineIconListItem(text=rtl(f"خطا در بارگذاری مشتریان: {exc}"))
            )

    def _dialog_customer_options(self, c):
        holder = {}
        def do_delete(*_a):
            if not self._allowed("customers.delete"):
                return
            try:
                database.delete_customer(c["id"])
                self._refresh_customers()
                holder["d"].dismiss()
            except Exception as exc:
                self._show_error(exc)

        buttons = [
            MDFlatButton(text=rtl("بستن"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
        ]
        if self._allowed("customers.delete"):
            buttons.insert(0, MDRaisedButton(text=rtl("حذف مشتری"), font_name="Vazirmatn", md_bg_color=self.colors.get("danger"), on_release=do_delete))
        dialog = MDDialog(
            title=rtl(f"مشتری: {c['name']}"),
            text=rtl(f"شرکت: {c.get('company') or '-'} | تلفن: {c.get('phone') or '-'}"),
            buttons=buttons
        )
        holder["d"] = dialog
        dialog.open()

    def _dialog_new_customer(self, *_args):
        if not self._allowed("customers.create"):
            return
        name_f = MDTextField(hint_text=rtl("نام و نام خانوادگی"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        company_f = MDTextField(hint_text=rtl("نام شرکت / سازمان"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        phone_f = MDTextField(hint_text=rtl("شماره تماس"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="190dp")
        content.add_widget(name_f)
        content.add_widget(company_f)
        content.add_widget(phone_f)

        holder = {}
        def save(*_a):
            n = name_f.text.strip()
            try:
                if not n:
                    raise ValueError("نام مشتری الزامی است.")
                database.create_customer(n, company=company_f.text.strip(), phone=phone_f.text.strip(), created_by=self.current_user.get("username", ""))
                self._refresh_customers()
                holder["d"].dismiss()
            except Exception as exc:
                self._show_error(exc)

        dialog = MDDialog(
            title=rtl("تعریف مشتری جدید"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", md_bg_color=self.colors.get("accent"), on_release=save),
            ]
        )
        holder["d"] = dialog
        dialog.open()

    # ------------------------------------------------------------------
    # 4) حقوق و دستمزد
    # ------------------------------------------------------------------
    def _build_payroll_tab(self):
        """ماژول کامل حقوق و دستمزد؛ همان پنل اختصاصی موبایل."""
        tab = TabItem(title=rtl("حقوق و دستمزد"))
        from views.payroll_screen import PayrollPanel

        self.payroll_panel = PayrollPanel()
        tab.add_widget(self.payroll_panel)
        self.tabs.add_widget(tab)

    def _refresh_payroll(self):
        panel = getattr(self, "payroll_panel", None)
        if panel is not None:
            panel.current_user = self.current_user
            panel.refresh()

