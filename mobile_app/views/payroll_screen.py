"""پنل حقوق و دستمزد در نسخه موبایل (Android/KivyMD).

این پنل همان سرویس :mod:`electrocalc.core.payroll` را مصرف می‌کند؛ بنابراین
محاسبات، مجوزها و قواعد قفل دوره با نسخه دسکتاپ یکسان است.
"""

import json

from kivy.uix.scrollview import ScrollView
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDFlatButton, MDRaisedButton
from kivymd.uix.card import MDCard
from core.zoom import ZoomDialog as MDDialog
from kivymd.uix.label import MDLabel
from kivymd.uix.list import MDList, TwoLineIconListItem, IconLeftWidget
from kivymd.uix.tab import MDTabsBase, MDTabs
from kivymd.uix.textfield import MDTextField

import core.payroll as pr
from rtl import rtl


class TabItem(MDBoxLayout, MDTabsBase):
    pass


class PayrollPanel(MDBoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", **kwargs)
        from kivy.app import App
        app = App.get_running_app()
        self.colors = getattr(app, "colors", {})
        self.current_user = getattr(app, "current_user", {}) or {}
        self.selected_run_id = None
        self._run_map = {}
        self._ui_signature = None
        self._tab_items = []

        self.tabs = MDTabs(
            background_color=self.colors.get("card", (1, 1, 1, 1)),
            text_color_active=self.colors.get("accent", (0.22, 0.40, 0.91, 1)),
            indicator_color=self.colors.get("accent", (0.22, 0.40, 0.91, 1)),
            tab_hint_x=True,
        )
        self.add_widget(self.tabs)
        # ساخت تب‌ها تا مشخص‌شدن کاربر مجاز به تعویق می‌افتد؛ پنل پیش از
        # ورود ساخته می‌شود و نباید با کاربر خالی به سرویس دسترسی بزند.
        self.refresh()

    def _ui_key(self):
        from kivy.app import App

        app = App.get_running_app()
        user = getattr(app, "current_user", {}) or {}
        return (
            id(app),
            user.get("username", "") if hasattr(user, "get") else "",
            frozenset(getattr(app, "current_permissions", ()) or ()),
        )

    def _add_tab(self, tab):
        self.tabs.add_widget(tab)
        self._tab_items.append(tab)

    def _clear_tabs(self):
        # MDTabs.clear_widgets() also visits the internal tab bar/carousel and
        # raises; removing our own MDTabsBase items is the supported path.
        for tab in list(self._tab_items):
            try:
                self.tabs.remove_widget(tab)
            except Exception:
                pass
        self._tab_items = []

    def _ensure_ui(self):
        if not self._allowed("payroll.view"):
            if self._ui_signature is not None:
                self._clear_tabs()
                self._ui_signature = None
            return False
        key = self._ui_key()
        if key != self._ui_signature:
            self._clear_tabs()
            self._build_runs_tab()
            self._build_employees_tab()
            self._build_rules_tab()
            self._build_attendance_tab()
            self._build_loans_tab()
            self._build_leave_tab()
            self._build_workshops_tab()
            self._build_config_tab()
            self._ui_signature = key
        return True

    def refresh(self):
        from kivy.app import App

        app = App.get_running_app()
        self.current_user = getattr(app, "current_user", {}) or {}
        if not self._ensure_ui():
            return
        self._refresh_runs()
        self._refresh_employees()
        self._refresh_rules()
        self._refresh_attendance()
        self._refresh_loans()
        self._refresh_leave()
        self._refresh_workshops()
        self._load_config()

    def _allowed(self, permission):
        from kivy.app import App
        app = App.get_running_app()
        return bool(
            app
            and hasattr(app, "has_permission")
            and app.has_permission(permission)
        )

    def _allowed_any(self, *permissions):
        return any(self._allowed(permission) for permission in permissions)

    def _show_message(self, title, text):
        dialog = MDDialog(
            title=rtl(title),
            text=rtl(text),
            buttons=[
                MDFlatButton(
                    text=rtl("بستن"),
                    font_name="Vazirmatn",
                    on_release=lambda *_: dialog.dismiss(),
                )
            ],
        )
        dialog.open()

    def _make_button(self, text, callback, color=None):
        return MDRaisedButton(
            text=rtl(text),
            font_name="Vazirmatn",
            size_hint_x=1,
            md_bg_color=color or self.colors.get("accent", (0.22, 0.40, 0.91, 1)),
            on_release=lambda *_: callback(),
        )

    # ------------------------------------------------------------------
    # ۱) تب دوره‌ها و فیش‌های حقوقی
    # ------------------------------------------------------------------
    def _build_runs_tab(self):
        tab = TabItem(title=rtl("دوره‌ها و فیش‌ها"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="16dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        self.summary_card = MDCard(
            orientation="vertical",
            size_hint=(1, None),
            height="150dp",
            padding="16dp",
            spacing="8dp",
            radius=[16, 16, 16, 16],
            elevation=0,
            md_bg_color=self.colors.get("card", (1, 1, 1, 1)),
        )
        self.summary_title = MDLabel(text=rtl("خلاصه پرداختی‌های حقوق"), font_name="Vazirmatn", font_style="H6", size_hint_y=None, height="28dp")
        self.summary_gross = MDLabel(text=rtl("جمع ناخالص: 0 تومان"), font_name="Vazirmatn", font_style="Subtitle1", size_hint_y=None, height="24dp")
        self.summary_net = MDLabel(text=rtl("خالص پرداختی: 0 تومان"), font_name="Vazirmatn", font_style="H6", theme_text_color="Custom", text_color=self.colors.get("accent"), size_hint_y=None, height="32dp")
        self.summary_card.add_widget(self.summary_title)
        self.summary_card.add_widget(self.summary_gross)
        self.summary_card.add_widget(self.summary_net)
        box.add_widget(self.summary_card)

        if self._allowed_any("payroll.create", "payroll.calculate"):
            box.add_widget(self._make_button("➕ ایجاد دوره حقوق", self._show_new_run_dialog))

        self.runs_list = MDList()
        box.add_widget(self.runs_list)

        self.slips_title = MDLabel(text=rtl("فیش‌های دوره انتخاب‌شده"), font_name="Vazirmatn", font_style="H6", size_hint_y=None, height="30dp")
        box.add_widget(self.slips_title)

        actions = MDBoxLayout(orientation="horizontal", spacing="8dp", size_hint_y=None, height="52dp")
        if self._allowed("payroll.approve"):
            actions.add_widget(self._make_button("✔️ تأیید دوره", self._approve_run, (0.06, 0.72, 0.51, 1)))
        if self._allowed("payroll.pay"):
            actions.add_widget(self._make_button("💳 ثبت پرداخت", self._mark_paid, (0.39, 0.40, 0.95, 1)))
        if actions.children:
            box.add_widget(actions)

        self.slips_list = MDList()
        box.add_widget(self.slips_list)

        slip_actions = MDBoxLayout(orientation="horizontal", spacing="8dp", size_hint_y=None, height="52dp")
        if self._allowed_any("payroll.edit", "payroll.calculate"):
            slip_actions.add_widget(self._make_button("🧾 ثبت/ویرایش فیش", self._show_add_slip_dialog, (0.02, 0.55, 0.75, 1)))
        if self._allowed("payroll.export"):
            slip_actions.add_widget(self._make_button("📊 خروجی اکسل", self._export_run_excel, (0.06, 0.72, 0.51, 1)))
        if self._allowed("payroll.delete"):
            slip_actions.add_widget(self._make_button("🗑 حذف دوره", self._delete_run, (0.85, 0.30, 0.30, 1)))
        if slip_actions.children:
            box.add_widget(slip_actions)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self._add_tab(tab)

    def _refresh_runs(self):
        self.runs_list.clear_widgets()
        self.slips_list.clear_widgets()
        runs = pr.list_payroll_runs(user=self.current_user)
        self._run_map = {}

        total_gross = sum(r.get("total_gross", 0) for r in runs)
        total_net = sum(r.get("total_net", 0) for r in runs)
        self.summary_gross.text = rtl(f"جمع ناخالص دوره‌ها: {int(round(total_gross)):,} تومان")
        self.summary_net.text = rtl(f"خالص پرداختی کل: {int(round(total_net)):,} تومان")

        if not runs:
            item = TwoLineIconListItem(text=rtl("هیچ دوره حقوقی یافت نشد"), secondary_text=rtl("برای شروع یک دوره جدید ایجاد کنید"))
            item.add_widget(IconLeftWidget(icon="receipt-text-outline"))
            self.runs_list.add_widget(item)
            self.selected_run_id = None
            return

        if self.selected_run_id not in {r["id"] for r in runs}:
            self.selected_run_id = runs[0]["id"]

        status_labels = {"draft": "پیش‌نویس", "approved": "تأییدشده", "paid": "پرداخت‌شده"}
        for r in runs:
            label = f"{r['period_name']} ({r['year']}/{r['month']}) - {status_labels.get(r['status'], r['status'])}"
            sub = f"خالص: {int(round(r.get('total_net', 0))):,} تومان"
            item = TwoLineIconListItem(
                text=rtl(label),
                secondary_text=rtl(sub),
                on_release=lambda _x, run_id=r["id"]: self._select_run(run_id),
            )
            icon = "check-circle-outline" if r["status"] == "approved" else (
                "cash-check" if r["status"] == "paid" else "file-document-edit-outline"
            )
            item.add_widget(IconLeftWidget(icon=icon))
            self.runs_list.add_widget(item)
            self._run_map[r["id"]] = r

        self._refresh_slips()

    def _select_run(self, run_id):
        self.selected_run_id = run_id
        self._refresh_slips()

    def _refresh_slips(self):
        self.slips_list.clear_widgets()
        if not self.selected_run_id:
            return
        slips = pr.list_slips_for_run(self.selected_run_id, user=self.current_user)
        if not slips:
            item = TwoLineIconListItem(text=rtl("برای این دوره فیشی ثبت نشده"), secondary_text=rtl("از نسخه دسکتاپ فیش صادر کنید"))
            item.add_widget(IconLeftWidget(icon="information-outline"))
            self.slips_list.add_widget(item)
            return
        for s in slips:
            txt = rtl(f"{s['full_name']} ({s['personnel_code']})")
            sub = rtl(f"خالص: {int(round(s['net_salary'])):,} تومان  |  کارکرد: {s['worked_days']} روز")
            item = TwoLineIconListItem(text=txt, secondary_text=sub, on_release=lambda x, slip=s: self._show_slip_detail(slip))
            item.add_widget(IconLeftWidget(icon="account-cash-outline"))
            self.slips_list.add_widget(item)

    def _show_slip_detail(self, slip):
        msg = (
            f"پرسنل: {slip['full_name']} ({slip['personnel_code']})\n"
            f"حقوق پایه: {int(round(slip['base_salary'])):,} تومان\n"
            f"اضافه‌کاری: {int(round(slip['overtime_amount'])):,} تومان\n"
            f"حق مسکن و بن: {int(round(slip['housing_allowance'] + slip['food_allowance'])):,} تومان\n"
            f"جمع ناخالص: {int(round(slip['gross_salary'])):,} تومان\n"
            f"بیمه کارمند: {int(round(slip['employee_insurance'])):,} تومان\n"
            f"مالیات: {int(round(slip['tax_amount'])):,} تومان\n"
            f"جمع کسورات: {int(round(slip['total_deductions'])):,} تومان\n"
            f"خالص پرداختی: {int(round(slip['net_salary'])):,} تومان\n"
            f"وضعیت: {slip.get('status', 'پیش‌نویس')}"
        )
        buttons = [MDFlatButton(text=rtl("بستن"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss())]
        if self._allowed("payroll.export"):
            def _export():
                try:
                    path = pr.export_payslip_pdf(slip["id"], user=self.current_user)
                    dialog.dismiss()
                    self._show_message("خروجی PDF", f"فایل ذخیره شد:\n{path}")
                except Exception as exc:
                    self._show_message("خطا", str(exc))
            buttons.insert(0, MDRaisedButton(text=rtl("خروجی PDF"), font_name="Vazirmatn", on_release=lambda *_: _export()))
        dialog = MDDialog(title=rtl("جزئیات فیش حقوقی"), text=rtl(msg), buttons=buttons)
        dialog.open()

    def _show_new_run_dialog(self):
        content = MDBoxLayout(orientation="vertical", spacing="10dp", size_hint_y=None, height="260dp")
        f_title = MDTextField(hint_text=rtl("عنوان دوره (مثلاً فروردین ۱۴۰۳)"), font_name="Vazirmatn")
        f_year = MDTextField(hint_text=rtl("سال (مثلاً 1403)"), font_name="Vazirmatn", text="1403", input_filter="int")
        f_month = MDTextField(hint_text=rtl("ماه (۱ تا ۱۲)"), font_name="Vazirmatn", input_filter="int")
        f_project = MDTextField(hint_text=rtl("شناسه پروژه (اختیاری — برای گزارش مالی)"), font_name="Vazirmatn", input_filter="int")
        for field in (f_title, f_year, f_month, f_project):
            content.add_widget(field)

        def _save(*_):
            try:
                project_id = int(f_project.text.strip()) if f_project.text.strip() else None
                pr.create_payroll_run(
                    period_name=f_title.text.strip(),
                    year=int(f_year.text or 0),
                    month=int(f_month.text or 0),
                    created_by=self.current_user.get("username", "mobile"),
                    project_id=project_id,
                    user=self.current_user,
                )
                dialog.dismiss()
                self._refresh_runs()
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dialog = MDDialog(
            title=rtl("ایجاد دوره حقوق"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("ایجاد"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        dialog.open()

    def _approve_run(self):
        if not self.selected_run_id:
            self._show_message("راهنما", "ابتدا یک دوره را انتخاب کنید.")
            return
        try:
            pr.approve_payroll_run(
                self.selected_run_id,
                approved_by=self.current_user.get("username", "mobile"),
                user=self.current_user,
            )
            self._refresh_runs()
            self._show_message("موفقیت", "دوره حقوق تأیید شد.")
        except Exception as exc:
            self._show_message("خطا", str(exc))

    def _mark_paid(self):
        if not self.selected_run_id:
            self._show_message("راهنما", "ابتدا یک دوره را انتخاب کنید.")
            return
        try:
            pr.mark_payroll_run_paid(self.selected_run_id, user=self.current_user)
            self._refresh_runs()
            self._show_message("موفقیت", "پرداخت حقوق ثبت شد.")
        except Exception as exc:
            self._show_message("خطا", str(exc))

    def _delete_run(self):
        if not self.selected_run_id:
            self._show_message("راهنما", "ابتدا یک دوره را انتخاب کنید.")
            return
        try:
            pr.delete_payroll_run(self.selected_run_id, user=self.current_user)
            self.selected_run_id = None
            self._refresh_runs()
            self._show_message("موفقیت", "دوره پیش‌نویس حذف شد.")
        except Exception as exc:
            self._show_message("خطا", str(exc))

    def _export_run_excel(self):
        if not self.selected_run_id:
            self._show_message("راهنما", "ابتدا یک دوره را انتخاب کنید.")
            return
        try:
            path = pr.export_payroll_excel(self.selected_run_id, user=self.current_user)
            self._show_message("خروجی اکسل", f"فایل ذخیره شد:\n{path}")
        except Exception as exc:
            self._show_message("خطا", str(exc))

    def _show_add_slip_dialog(self):
        if not self.selected_run_id:
            self._show_message("راهنما", "ابتدا یک دوره را انتخاب کنید.")
            return
        employees = pr.list_employees(status="active", user=self.current_user)
        if not employees:
            self._show_message("راهنما", "هیچ پرسنل فعالی ثبت نشده است.")
            return
        codes = {e["personnel_code"]: e for e in employees}

        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="520dp")
        f_code = MDTextField(hint_text=rtl("کد پرسنلی (مثلاً EMP-1001)"), font_name="Vazirmatn")
        f_days = MDTextField(hint_text=rtl("روز کارکرد (۰ تا ۳۱)"), font_name="Vazirmatn", text="30", input_filter="float")
        f_overtime = MDTextField(hint_text=rtl("ساعات اضافه‌کاری"), font_name="Vazirmatn", text="0", input_filter="float")
        f_housing = MDTextField(hint_text=rtl("حق مسکن (تومان)"), font_name="Vazirmatn", text="0", input_filter="float")
        f_food = MDTextField(hint_text=rtl("بن کارگری (تومان)"), font_name="Vazirmatn", text="0", input_filter="float")
        f_child = MDTextField(hint_text=rtl("حق اولاد (تومان)"), font_name="Vazirmatn", text="0", input_filter="float")
        f_other_add = MDTextField(hint_text=rtl("سایر مزایا (تومان)"), font_name="Vazirmatn", text="0", input_filter="float")
        f_advance = MDTextField(hint_text=rtl("مساعده (تومان)"), font_name="Vazirmatn", text="0", input_filter="float")
        f_loan = MDTextField(hint_text=rtl("اقساط وام (خالی = کسر خودکار اقساط سررسید)"), font_name="Vazirmatn", text="", input_filter="float")
        f_other_ded = MDTextField(hint_text=rtl("سایر کسورات (تومان)"), font_name="Vazirmatn", text="0", input_filter="float")
        for field in (
            f_code, f_days, f_overtime, f_housing, f_food, f_child,
            f_other_add, f_advance, f_loan, f_other_ded,
        ):
            content.add_widget(field)

        def _save(*_):
            employee = codes.get((f_code.text or "").strip())
            if not employee:
                self._show_message("خطا", "کد پرسنلی معتبر از فهرست پرسنل فعال انتخاب کنید.")
                return
            try:
                slip_data = {
                    "worked_days": float(f_days.text or 30),
                    "overtime_hours": float(f_overtime.text or 0),
                    "housing_allowance": float(f_housing.text or 0),
                    "food_allowance": float(f_food.text or 0),
                    "child_allowance": float(f_child.text or 0),
                    "other_allowances": float(f_other_add.text or 0),
                    "advance_deduction": float(f_advance.text or 0),
                    "other_deductions": float(f_other_ded.text or 0),
                }
                if (f_loan.text or "").strip():
                    slip_data["loan_deduction"] = float(f_loan.text)
                pr.save_slip_in_run(
                    self.selected_run_id,
                    employee["id"],
                    slip_data,
                    user=self.current_user,
                )
                dialog.dismiss()
                self._refresh_runs()
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dialog = MDDialog(
            title=rtl("ثبت/ویرایش فیش حقوقی"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("محاسبه و ذخیره"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        dialog.open()

    # ------------------------------------------------------------------
    # ۲) تب لیست پرسنل
    # ------------------------------------------------------------------
    def _build_employees_tab(self):
        tab = TabItem(title=rtl("پرونده پرسنل"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="16dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        if self._allowed("payroll.employees.manage"):
            box.add_widget(self._make_button("➕ ثبت پرسنل جدید", self._show_add_employee_dialog))

        self.employees_list = MDList()
        box.add_widget(self.employees_list)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self._add_tab(tab)

    def _refresh_employees(self):
        self.employees_list.clear_widgets()
        employees = pr.list_employees(user=self.current_user)

        if not employees:
            item = TwoLineIconListItem(text=rtl("هیچ پرسنلی ثبت نشده است"), secondary_text=rtl("از دکمه بالا برای افزودن استفاده کنید"))
            item.add_widget(IconLeftWidget(icon="account-group-outline"))
            self.employees_list.add_widget(item)
            return

        for e in employees:
            txt = rtl(f"{e['full_name']} - کد: {e['personnel_code']}")
            sub = rtl(f"سمت: {e.get('job_title', 'کارمند')}  |  حقوق پایه: {int(round(e.get('base_salary', 0))):,} تومان")
            item = TwoLineIconListItem(
                text=txt, secondary_text=sub,
                on_release=lambda _x, emp=e: self._show_personnel_file_dialog(emp),
            )
            item.add_widget(IconLeftWidget(icon="card-account-details-outline"))
            self.employees_list.add_widget(item)

    def _show_add_employee_dialog(self):
        content = MDBoxLayout(orientation="vertical", spacing="10dp", size_hint_y=None, height="400dp")

        f_code = MDTextField(hint_text=rtl("کد پرسنلی"), font_name="Vazirmatn")
        f_name = MDTextField(hint_text=rtl("نام و خانوادگی"), font_name="Vazirmatn")
        f_title = MDTextField(hint_text=rtl("سمت شغلی"), font_name="Vazirmatn", text="کارشناس")
        f_phone = MDTextField(hint_text=rtl("شماره تماس"), font_name="Vazirmatn")
        f_salary = MDTextField(hint_text=rtl("حقوق پایه (تومان)"), font_name="Vazirmatn", text="0", input_filter="float")

        for field in (f_code, f_name, f_title, f_phone, f_salary):
            content.add_widget(field)

        def _save(*_):
            if not f_code.text or not f_name.text:
                self._show_message("خطا", "کد پرسنلی و نام کامل الزامی هستند.")
                return
            try:
                pr.create_employee(
                    {
                        "personnel_code": f_code.text.strip(),
                        "full_name": f_name.text.strip(),
                        "job_title": f_title.text.strip(),
                        "phone": f_phone.text.strip(),
                        "base_salary": float(f_salary.text.strip() or 0),
                    },
                    user=self.current_user,
                )
                dialog.dismiss()
                self._refresh_employees()
            except Exception as ex:
                self._show_message("خطا", str(ex))

        dialog = MDDialog(
            title=rtl("ثبت پرسنل جدید"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        dialog.open()

    # ------------------------------------------------------------------
    # ۳) تب قواعد حقوق و فرمول‌ها
    # ------------------------------------------------------------------
    def _build_rules_tab(self):
        tab = TabItem(title=rtl("قواعد و فرمول‌ها"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="16dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        if self._allowed("payroll.rules.manage"):
            box.add_widget(self._make_button("➕ قانون/فرمول جدید", self._show_rule_dialog))

        self.rules_list = MDList()
        box.add_widget(self.rules_list)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self._add_tab(tab)

    def _refresh_rules(self):
        if not hasattr(self, "rules_list"):
            return
        self.rules_list.clear_widgets()
        rules = pr.list_payroll_rules(user=self.current_user)
        if not rules:
            item = TwoLineIconListItem(
                text=rtl("هیچ قاعده‌ای تعریف نشده"),
                secondary_text=rtl("برای افزودن قاعده از دکمه بالا استفاده کنید"),
            )
            item.add_widget(IconLeftWidget(icon="sigma"))
            self.rules_list.add_widget(item)
            return
        for rule in rules:
            amount = ""
            if rule.get("rule_type") == "fixed":
                amount = f"مبلغ ثابت: {int(round(rule.get('fixed_amount') or 0)):,} تومان"
            elif rule.get("rule_type") == "percentage":
                amount = f"درصد: {float(rule.get('percentage_rate') or 0) * 100:g}٪ از {rule.get('base_variable') or 'base_salary'}"
            elif rule.get("rule_type") == "bracket":
                amount = "محاسبه براکتی"
            else:
                amount = rule.get("formula_expression") or "فرمول"
            sub = rtl(
                f"{rule.get('category') or 'earning'} | {rule.get('rule_type') or 'formula'} | {amount}"
                f" | {'فعال' if rule.get('is_enabled', 1) else 'غیرفعال'}"
            )
            item = TwoLineIconListItem(text=rtl(rule.get("title") or rule.get("rule_code") or "قاعده"), secondary_text=sub)
            item.add_widget(IconLeftWidget(icon="function-variant"))
            self.rules_list.add_widget(item)

    def _show_rule_dialog(self):
        content = MDBoxLayout(orientation="vertical", spacing="6dp", size_hint_y=None, height="560dp")
        scroll = ScrollView(bar_width="0dp")
        fields_box = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None)
        fields_box.bind(minimum_height=fields_box.setter("height"))
        scroll.add_widget(fields_box)
        content.add_widget(scroll)
        fields = {}
        specs = [
            ("rule_code", "کد قاعده (مثلاً BONUS-01)", ""),
            ("title", "عنوان قاعده", ""),
            ("category", "دسته: earning/deduction/bonus/commission", "earning"),
            ("rule_type", "نوع: fixed/percentage/formula/bracket", "fixed"),
            ("fixed_amount", "مبلغ ثابت (تومان)", "0", "float"),
            ("percentage_rate", "نرخ درصد (۰.۱۰ = ۱۰٪)", "0", "float"),
            ("base_variable", "متغیر پایه", "base_salary"),
            ("formula_expression", "فرمول (اختیاری)", ""),
            ("brackets_json", "پله‌ها JSON برای bracket", "[]"),
            ("exemption_amount", "معافیت قاعده (تومان)", "0", "float"),
            ("target_type", "هدف: all/employee/department", "all"),
            ("target_value", "مقدار هدف (اختیاری)", ""),
            ("start_date", "تاریخ شروع (YYYY-MM-DD)", ""),
            ("end_date", "تاریخ پایان (YYYY-MM-DD)", ""),
            ("is_taxable", "مشمول مالیات (0/1)", "0", "int"),
            ("is_insurable", "مشمول بیمه (0/1)", "0", "int"),
        ]
        for key, hint, default, *rest in specs:
            filt = rest[0] if rest else None
            field = MDTextField(hint_text=rtl(hint), font_name="Vazirmatn", text=default)
            if filt:
                field.input_filter = filt
            fields[key] = field
            fields_box.add_widget(field)

        def _save(*_):
            try:
                data = {key: field.text for key, field in fields.items()}
                for numeric in ("fixed_amount", "percentage_rate", "exemption_amount"):
                    data[numeric] = float(data.get(numeric) or 0)
                for flag in ("is_taxable", "is_insurable"):
                    data[flag] = bool(int(float(data.get(flag) or 0)))
                for optional in ("start_date", "end_date", "target_value", "formula_expression"):
                    if not str(data.get(optional) or "").strip():
                        data[optional] = None
                data["brackets"] = json.loads(data.get("brackets_json") or "[]")
                data.pop("brackets_json", None)
                pr.save_payroll_rule(data, user=self.current_user)
                dialog.dismiss()
                self._refresh_rules()
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dialog = MDDialog(
            title=rtl("ثبت قاعده حقوقی"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        dialog.open()

    # ------------------------------------------------------------------
    # ۴) تب حضور و شیفت‌ها
    # ------------------------------------------------------------------
    def _build_attendance_tab(self):
        tab = TabItem(title=rtl("حضور و شیفت"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="16dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        if self._allowed("payroll.attendance.manage"):
            row = MDBoxLayout(orientation="horizontal", spacing="8dp", size_hint_y=None, height="52dp")
            row.add_widget(self._make_button("🕒 ثبت کارکرد", self._show_attendance_dialog, (0.02, 0.55, 0.75, 1)))
            row.add_widget(self._make_button("🌙 شیفت جدید", self._show_shift_dialog, (0.39, 0.40, 0.95, 1)))
            box.add_widget(row)

        self.attendance_list = MDList()
        box.add_widget(self.attendance_list)

        self.shifts_title = MDLabel(text=rtl("شیفت‌های تعریف‌شده"), font_name="Vazirmatn", font_style="H6", size_hint_y=None, height="30dp")
        box.add_widget(self.shifts_title)
        self.shifts_list = MDList()
        box.add_widget(self.shifts_list)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self._add_tab(tab)

    def _refresh_attendance(self):
        if not hasattr(self, "attendance_list"):
            return
        self.attendance_list.clear_widgets()
        self.shifts_list.clear_widgets()

        employees = pr.list_employees(user=self.current_user)
        self._employee_map = {e["id"]: e for e in employees}
        records = pr.list_attendance_records(user=self.current_user)
        if not records:
            item = TwoLineIconListItem(text=rtl("کارکردی ثبت نشده"), secondary_text=rtl("برای افزودن از دکمه بالا استفاده کنید"))
            item.add_widget(IconLeftWidget(icon="calendar-blank-outline"))
            self.attendance_list.add_widget(item)
        else:
            for rec in records[:100]:
                emp = self._employee_map.get(rec.get("employee_id"), {})
                name = emp.get("full_name") or emp.get("personnel_code") or str(rec.get("employee_id"))
                sub = rtl(
                    f"{rec.get('work_date')} | کارکرد: {rec.get('worked_hours') or 0}س "
                    f"| اضافه‌کاری: {rec.get('overtime_hours') or 0}س | شب: {rec.get('night_hours') or 0}س"
                )
                item = TwoLineIconListItem(text=rtl(name), secondary_text=sub)
                item.add_widget(IconLeftWidget(icon="calendar-check-outline"))
                self.attendance_list.add_widget(item)

        shifts = pr.list_shifts(user=self.current_user)
        if not shifts:
            item = TwoLineIconListItem(text=rtl("شیکتی تعریف نشده"), secondary_text=rtl("برای افزودن از دکمه بالا استفاده کنید"))
            item.add_widget(IconLeftWidget(icon="weather-night"))
            self.shifts_list.add_widget(item)
        else:
            for shift in shifts:
                sub = rtl(f"{shift.get('start_time')} تا {shift.get('end_time')} | {shift.get('standard_hours') or 8} ساعت")
                item = TwoLineIconListItem(text=rtl(shift.get("title") or "شیفت"), secondary_text=sub)
                item.add_widget(IconLeftWidget(icon="clock-outline"))
                self.shifts_list.add_widget(item)

    def _show_attendance_dialog(self):
        employees = pr.list_employees(status="active", user=self.current_user)
        if not employees:
            self._show_message("راهنما", "هیچ پرسنل فعالی ثبت نشده است.")
            return
        codes = {e["personnel_code"]: e for e in employees}
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="620dp")
        specs = [
            ("personnel_code", "کد پرسنلی", ""),
            ("work_date", "تاریخ کارکرد (YYYY-MM-DD)", ""),
            ("worked_hours", "ساعات کارکرد", "8", "float"),
            ("overtime_hours", "اضافه‌کاری", "0", "float"),
            ("night_hours", "شب‌کاری", "0", "float"),
            ("holiday_hours", "تعطیلی", "0", "float"),
            ("mission_hours", "ماموریت", "0", "float"),
            ("absence_hours", "غیبت", "0", "float"),
            ("leave_hours", "مرخصی", "0", "float"),
            ("notes", "یادداشت", ""),
        ]
        fields = {}
        for key, hint, default, *rest in specs:
            field = MDTextField(hint_text=rtl(hint), font_name="Vazirmatn", text=default)
            if rest:
                field.input_filter = rest[0]
            fields[key] = field
            content.add_widget(field)

        def _save(*_):
            employee = codes.get((fields["personnel_code"].text or "").strip())
            if not employee:
                self._show_message("خطا", "کد پرسنلی معتبر از فهرست پرسنل فعال انتخاب کنید.")
                return
            try:
                data = {"employee_id": employee["id"], "work_date": fields["work_date"].text.strip()}
                for key in ("worked_hours", "overtime_hours", "night_hours", "holiday_hours", "mission_hours", "absence_hours", "leave_hours"):
                    data[key] = float(fields[key].text or 0)
                data["notes"] = fields["notes"].text.strip() or None
                pr.save_attendance_record(data, user=self.current_user)
                dialog.dismiss()
                self._refresh_attendance()
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dialog = MDDialog(
            title=rtl("ثبت کارکرد پرسنل"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        dialog.open()

    def _show_shift_dialog(self):
        content = MDBoxLayout(orientation="vertical", spacing="10dp", size_hint_y=None, height="280dp")
        fields = {}
        specs = [
            ("title", "عنوان شیفت", ""),
            ("start_time", "ساعت شروع (HH:MM)", ""),
            ("end_time", "ساعت پایان (HH:MM)", ""),
            ("standard_hours", "ساعات استاندارد", "8", "float"),
            ("is_night_shift", "شیفت شب (0/1)", "0", "int"),
        ]
        for key, hint, default, *rest in specs:
            field = MDTextField(hint_text=rtl(hint), font_name="Vazirmatn", text=default)
            if rest:
                field.input_filter = rest[0]
            fields[key] = field
            content.add_widget(field)

        def _save(*_):
            try:
                data = {key: field.text for key, field in fields.items()}
                data["standard_hours"] = float(data.get("standard_hours") or 8)
                data["is_night_shift"] = bool(int(float(data.get("is_night_shift") or 0)))
                pr.save_shift(data, user=self.current_user)
                dialog.dismiss()
                self._refresh_attendance()
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dialog = MDDialog(
            title=rtl("ثبت شیفت کاری"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        dialog.open()

    # ------------------------------------------------------------------
    # ۴/ب) تب وام و مساعده پرسنل
    # ------------------------------------------------------------------
    _LOAN_STATUS_LABELS = {
        "active": "فعال", "completed": "تسویه‌شده", "cancelled": "لغوشده",
    }
    _LOAN_TYPE_LABELS = {"loan": "وام", "advance": "مساعده"}
    _INSTALLMENT_STATUS_LABELS = {
        "pending": "در انتظار", "partial": "پرداخت جزئی",
        "paid": "پرداخت‌شده", "cancelled": "باطل",
    }

    def _build_loans_tab(self):
        tab = TabItem(title=rtl("وام و مساعده"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="16dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        if self._allowed("payroll.loans.manage"):
            box.add_widget(self._make_button("💳 ثبت وام/مساعده جدید", self._show_loan_dialog, (0.39, 0.40, 0.95, 1)))

        self.loans_list = MDList()
        box.add_widget(self.loans_list)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self._add_tab(tab)

    def _refresh_loans(self):
        if not hasattr(self, "loans_list"):
            return
        self.loans_list.clear_widgets()
        loans = pr.list_loans(user=self.current_user)
        if not loans:
            item = TwoLineIconListItem(
                text=rtl("وام یا مساعده‌ای ثبت نشده"),
                secondary_text=rtl("برای افزودن از دکمه بالا استفاده کنید"),
            )
            item.add_widget(IconLeftWidget(icon="cash-remove"))
            self.loans_list.add_widget(item)
            return
        for loan in loans:
            loan_type = self._LOAN_TYPE_LABELS.get(loan.get("loan_type"), loan.get("loan_type"))
            status = self._LOAN_STATUS_LABELS.get(loan.get("status"), loan.get("status"))
            txt = rtl(f"{loan.get('full_name', '')} | {loan_type} «{loan.get('title', '')}»")
            sub = rtl(
                f"مانده: {int(round(loan.get('outstanding') or 0)):,} تومان"
                f" | سررسید بعدی: {loan.get('next_due_date') or '—'} | {status}"
            )
            item = TwoLineIconListItem(
                text=txt,
                secondary_text=sub,
                on_release=lambda _x, lid=loan["id"]: self._show_loan_detail(lid),
            )
            item.add_widget(IconLeftWidget(icon="account-cash-outline"))
            self.loans_list.add_widget(item)

    def _confirm_action(self, title, text, on_yes):
        dialog = MDDialog(
            title=rtl(title),
            text=rtl(text),
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(
                    text=rtl("تأیید"), font_name="Vazirmatn",
                    on_release=lambda *_: (dialog.dismiss(), on_yes()),
                ),
            ],
        )
        dialog.open()

    def _show_loan_dialog(self):
        employees = pr.list_employees(status="active", user=self.current_user)
        if not employees:
            self._show_message("راهنما", "هیچ پرسنل فعالی ثبت نشده است.")
            return
        codes = {e["personnel_code"]: e for e in employees}

        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="480dp")
        specs = [
            ("personnel_code", "کد پرسنلی", ""),
            ("loan_type", "نوع: loan=وام / advance=مساعده", "loan"),
            ("title", "عنوان وام/مساعده", ""),
            ("principal", "مبلغ کل (تومان)", "0", "float"),
            ("installment_count", "تعداد اقساط", "1", "int"),
            ("first_due_date", "سررسید اولین قسط (YYYY-MM-DD)", ""),
            ("notes", "توضیحات", ""),
        ]
        fields = {}
        for key, hint, default, *rest in specs:
            field = MDTextField(hint_text=rtl(hint), font_name="Vazirmatn", text=default)
            if rest:
                field.input_filter = rest[0]
            fields[key] = field
            content.add_widget(field)

        def _save(*_):
            employee = codes.get((fields["personnel_code"].text or "").strip())
            if not employee:
                self._show_message("خطا", "کد پرسنلی معتبر از فهرست پرسنل فعال انتخاب کنید.")
                return
            try:
                data = {
                    "employee_id": employee["id"],
                    "loan_type": (fields["loan_type"].text or "loan").strip().lower(),
                    "title": fields["title"].text.strip(),
                    "principal": float(fields["principal"].text or 0),
                    "installment_count": int(float(fields["installment_count"].text or 1)),
                    "first_due_date": fields["first_due_date"].text.strip() or None,
                    "notes": fields["notes"].text.strip() or None,
                }
                pr.create_loan(data, user=self.current_user)
                dialog.dismiss()
                self._refresh_loans()
                self._show_message("موفقیت", "وام/مساعده و جدول اقساط آن ثبت شد.")
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dialog = MDDialog(
            title=rtl("ثبت وام/مساعده"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("ثبت"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        dialog.open()

    def _show_loan_detail(self, loan_id):
        loan = pr.get_loan(loan_id, user=self.current_user)
        if not loan:
            self._show_message("خطا", "وام یافت نشد.")
            return

        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="430dp")
        scroll = ScrollView(bar_width="0dp")
        inner = MDBoxLayout(orientation="vertical", spacing="6dp", size_hint_y=None)
        inner.bind(minimum_height=inner.setter("height"))

        loan_type = self._LOAN_TYPE_LABELS.get(loan.get("loan_type"), loan.get("loan_type"))
        status = self._LOAN_STATUS_LABELS.get(loan.get("status"), loan.get("status"))
        summary = MDLabel(
            text=rtl(
                f"{loan.get('full_name', '')} | {loan_type} «{loan.get('title', '')}»\n"
                f"مبلغ: {int(round(loan.get('principal') or 0)):,} تومان | مانده: "
                f"{int(round(loan.get('outstanding') or 0)):,} تومان | {status}"
            ),
            font_name="Vazirmatn", font_style="Subtitle1", size_hint_y=None, height="64dp",
        )
        inner.add_widget(summary)

        inst_list = MDList()
        can_manage = self._allowed("payroll.loans.manage")
        for inst in loan.get("installments", []):
            inst_status = self._INSTALLMENT_STATUS_LABELS.get(inst.get("status"), inst.get("status"))
            sub = rtl(
                f"سررسید: {inst.get('due_date') or '—'} | مبلغ: {int(round(inst.get('amount') or 0)):,}"
                f" | مانده: {int(round(inst.get('remaining') or 0)):,} | {inst_status}"
            )
            item = TwoLineIconListItem(text=rtl(f"قسط {inst['installment_no']}"), secondary_text=sub)
            item.add_widget(IconLeftWidget(icon="cash-minus"))
            if can_manage and inst.get("status") in ("pending", "partial"):
                item.on_release = (
                    lambda _x, iid=inst["id"], no=inst["installment_no"], rem=inst.get("remaining") or 0:
                    self._confirm_action(
                        "تسویه قسط",
                        f"مانده قسط {no} ({int(round(rem)):,} تومان) تسویه شود؟",
                        lambda: self._pay_installment(iid),
                    )
                )
            inst_list.add_widget(item)
        inner.add_widget(inst_list)
        scroll.add_widget(inner)
        content.add_widget(scroll)

        buttons = [MDFlatButton(text=rtl("بستن"), font_name="Vazirmatn", on_release=lambda *_: detail.dismiss())]
        if can_manage and loan.get("status") == "active":
            buttons.insert(0, MDRaisedButton(
                text=rtl("تسویه کامل وام"), font_name="Vazirmatn",
                on_release=lambda *_: (
                    detail.dismiss(),
                    self._confirm_action(
                        "تسویه کامل",
                        f"کل مانده ({int(round(loan.get('outstanding') or 0)):,} تومان) تسویه شود؟",
                        lambda: self._settle_loan(loan_id),
                    ),
                ),
            ))
            buttons.insert(0, MDRaisedButton(
                text=rtl("لغو وام"), font_name="Vazirmatn",
                on_release=lambda *_: (
                    detail.dismiss(),
                    self._confirm_action(
                        "لغو وام",
                        "اقساط تسویه‌نشده باطل می‌شوند. ادامه می‌دهید؟",
                        lambda: self._cancel_loan(loan_id),
                    ),
                ),
            ))

        detail = MDDialog(title=rtl("جزئیات وام/مساعده"), type="custom", content_cls=content, buttons=buttons)
        detail.open()

    def _pay_installment(self, installment_id):
        try:
            pr.record_loan_payment(installment_id, user=self.current_user)
            self._refresh_loans()
            self._show_message("موفقیت", "پرداخت قسط ثبت شد.")
        except Exception as exc:
            self._show_message("خطا", str(exc))

    def _settle_loan(self, loan_id):
        try:
            pr.settle_loan(loan_id, user=self.current_user)
            self._refresh_loans()
            self._show_message("موفقیت", "وام به‌صورت کامل تسویه شد.")
        except Exception as exc:
            self._show_message("خطا", str(exc))

    def _cancel_loan(self, loan_id):
        try:
            pr.cancel_loan(loan_id, user=self.current_user)
            self._refresh_loans()
            self._show_message("موفقیت", "وام لغو شد.")
        except Exception as exc:
            self._show_message("خطا", str(exc))

    # ------------------------------------------------------------------
    # ۵) تب تنظیمات مالیات و بیمه
    # ------------------------------------------------------------------
    def _build_config_tab(self):
        tab = TabItem(title=rtl("تنظیمات"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="10dp", padding="16dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        self.cfg_country = MDTextField(hint_text=rtl("کشور (IR)"), font_name="Vazirmatn", text="IR")
        self.cfg_year = MDTextField(hint_text=rtl("سال مالی"), font_name="Vazirmatn", text="1403", input_filter="int")
        self.cfg_exemption = MDTextField(hint_text=rtl("سقف معافیت ماهانه (تومان)"), font_name="Vazirmatn", input_filter="float")
        self.cfg_emp_rate = MDTextField(hint_text=rtl("نرخ بیمه کارمند (٪)"), font_name="Vazirmatn", input_filter="float")
        self.cfg_empr_rate = MDTextField(hint_text=rtl("نرخ بیمه کارفرما (٪)"), font_name="Vazirmatn", input_filter="float")
        self.cfg_overtime = MDTextField(hint_text=rtl("ضریب اضافه‌کاری"), font_name="Vazirmatn", text="1.4", input_filter="float")
        self.cfg_hours = MDTextField(hint_text=rtl("ساعات کار ماهانه"), font_name="Vazirmatn", text="176", input_filter="float")
        self.cfg_housing = MDTextField(hint_text=rtl("حق مسکن پیش‌فرض (تومان)"), font_name="Vazirmatn", input_filter="float")
        self.cfg_food = MDTextField(hint_text=rtl("بن کارگری پیش‌فرض (تومان)"), font_name="Vazirmatn", input_filter="float")
        self.cfg_child = MDTextField(hint_text=rtl("حق اولاد هر فرزند (تومان)"), font_name="Vazirmatn", input_filter="float")
        self.cfg_brackets = MDTextField(
            hint_text=rtl("پله‌های مالیاتی JSON"),
            font_name="Vazirmatn",
            multiline=True,
        )

        for field in (
            self.cfg_country, self.cfg_year, self.cfg_exemption,
            self.cfg_emp_rate, self.cfg_empr_rate, self.cfg_overtime,
            self.cfg_hours, self.cfg_housing, self.cfg_food,
            self.cfg_child, self.cfg_brackets,
        ):
            box.add_widget(field)

        if self._allowed("payroll.settings"):
            box.add_widget(self._make_button("💾 ذخیره تنظیمات", self._save_config, (0.06, 0.72, 0.51, 1)))

        if self._allowed_any("payroll.export", "payroll.view"):
            exp_row = MDBoxLayout(orientation="horizontal", spacing="8dp", size_hint_y=None, height="52dp")
            exp_row.add_widget(self._make_button("🏦 فایل بانکی", lambda: self._mobile_export("bank")))
            exp_row.add_widget(self._make_button("🛡️ بیمه", lambda: self._mobile_export("insurance")))
            box.add_widget(exp_row)
            exp_row2 = MDBoxLayout(orientation="horizontal", spacing="8dp", size_hint_y=None, height="52dp")
            exp_row2.add_widget(self._make_button("📊 مالیات", lambda: self._mobile_export("tax")))
            exp_row2.add_widget(self._make_button("📄 مالیات CSV", lambda: self._mobile_export("tax_csv")))
            box.add_widget(exp_row2)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self._add_tab(tab)

    def _load_config(self):
        try:
            country = (self.cfg_country.text or "IR").strip().upper()
            year = int(self.cfg_year.text or 1403)
            cfg = pr.get_payroll_config(country, year, user=self.current_user)
        except Exception:
            cfg = {}
        self.cfg_exemption.text = str(int(cfg.get("tax_exemption_monthly", 0)))
        self.cfg_emp_rate.text = str(float(cfg.get("employee_insurance_rate", 0)) * 100)
        self.cfg_empr_rate.text = str(float(cfg.get("employer_insurance_rate", 0)) * 100)
        self.cfg_overtime.text = str(cfg.get("overtime_rate", 1.4))
        self.cfg_hours.text = str(cfg.get("work_hours_monthly", 176))
        self.cfg_housing.text = str(int(cfg.get("housing_allowance_default", 0)))
        self.cfg_food.text = str(int(cfg.get("food_allowance_default", 0)))
        self.cfg_child.text = str(int(cfg.get("child_allowance_per_child", 0)))
        self.cfg_brackets.text = json.dumps(cfg.get("tax_brackets", []), ensure_ascii=False)

    def _save_config(self):
        try:
            data = {
                "country": (self.cfg_country.text or "IR").strip().upper(),
                "year": int(self.cfg_year.text or 0),
                "title": f"تنظیمات حقوق {self.cfg_country.text} {self.cfg_year.text}",
                "tax_exemption_monthly": float(self.cfg_exemption.text or 0),
                "employee_insurance_rate": float(self.cfg_emp_rate.text or 0) / 100.0,
                "employer_insurance_rate": float(self.cfg_empr_rate.text or 0) / 100.0,
                "overtime_rate": float(self.cfg_overtime.text or 1.4),
                "work_hours_monthly": float(self.cfg_hours.text or 176),
                "housing_allowance_default": float(self.cfg_housing.text or 0),
                "food_allowance_default": float(self.cfg_food.text or 0),
                "child_allowance_per_child": float(self.cfg_child.text or 0),
                "tax_brackets": json.loads(self.cfg_brackets.text or "[]"),
            }
            pr.save_payroll_config(data, user=self.current_user)
            self._load_config()
            self._show_message("موفقیت", "تنظیمات مالیات و بیمه ذخیره شد.")
        except Exception as exc:
            self._show_message("خطا", str(exc))

    # ------------------------------------------------------------------
    # ۴/ج) تب مرخصی، غیبت و مأموریت پرسنل
    # ------------------------------------------------------------------
    _LEAVE_STATUS_LABELS = {
        "pending": "در انتظار", "approved": "تأییدشده",
        "rejected": "ردشده", "cancelled": "لغوشده",
    }

    def _build_leave_tab(self):
        tab = TabItem(title=rtl("مرخصی و مأموریت"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="16dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        if self._allowed("payroll.leave.manage"):
            row = MDBoxLayout(orientation="horizontal", spacing="8dp", size_hint_y=None, height="52dp")
            row.add_widget(self._make_button("📋 درخواست جدید", self._show_leave_dialog, (0.02, 0.55, 0.75, 1)))
            row.add_widget(self._make_button("⚖️ مانده استحقاقی", self._show_leave_balance_dialog, (0.39, 0.40, 0.95, 1)))
            box.add_widget(row)

        self.leave_title = MDLabel(
            text=rtl("درخواست‌های مرخصی و مأموریت"), font_name="Vazirmatn",
            font_style="H6", size_hint_y=None, height="30dp",
        )
        box.add_widget(self.leave_title)
        self.leave_list = MDList()
        box.add_widget(self.leave_list)

        self.leave_bal_title = MDLabel(
            text=rtl("مانده استحقاقی"), font_name="Vazirmatn",
            font_style="H6", size_hint_y=None, height="30dp",
        )
        box.add_widget(self.leave_bal_title)
        self.leave_bal_list = MDList()
        box.add_widget(self.leave_bal_list)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self._add_tab(tab)

    def _refresh_leave(self):
        if not hasattr(self, "leave_list"):
            return
        self.leave_list.clear_widgets()
        self.leave_bal_list.clear_widgets()

        employees = pr.list_employees(user=self.current_user)
        self._leave_emp_map = {
            e["id"]: f"{e.get('full_name') or ''} ({e.get('personnel_code') or ''})"
            for e in employees
        }
        requests = pr.list_leave_requests(user=self.current_user)
        if not requests:
            item = TwoLineIconListItem(
                text=rtl("درخواست مرخصی ثبت نشده"),
                secondary_text=rtl("برای افزودن از دکمه بالا استفاده کنید"),
            )
            item.add_widget(IconLeftWidget(icon="calendar-remove-outline"))
            self.leave_list.add_widget(item)
        else:
            for req in requests[:100]:
                name = self._leave_emp_map.get(req.get("employee_id"), str(req.get("employee_id")))
                status = self._LEAVE_STATUS_LABELS.get(req.get("status"), req.get("status"))
                txt = rtl(f"{name} | {req.get('leave_type_label') or req.get('leave_type')}")
                sub = rtl(
                    f"{req.get('start_date')} تا {req.get('end_date')}"
                    f" | {req.get('days') or 0} روز | {status}"
                )
                item = TwoLineIconListItem(
                    text=txt,
                    secondary_text=sub,
                    on_release=lambda _x, rid=req["id"]: self._show_leave_detail(rid),
                )
                item.add_widget(IconLeftWidget(icon="calendar-clock-outline"))
                self.leave_list.add_widget(item)

        balances = pr.list_leave_balances(user=self.current_user)
        if balances:
            for bal in balances:
                name = self._leave_emp_map.get(bal.get("employee_id"), str(bal.get("employee_id")))
                txt = rtl(f"{name} | {bal.get('leave_type_label') or bal.get('leave_type')}")
                sub = rtl(
                    f"سال {bal.get('year')} | استحقاقی: {bal.get('entitled_days') or 0}"
                    f" | استفاده: {bal.get('used_days') or 0} | مانده: {bal.get('remaining_days') or 0}"
                )
                item = TwoLineIconListItem(text=txt, secondary_text=sub)
                item.add_widget(IconLeftWidget(icon="scale-balance"))
                self.leave_bal_list.add_widget(item)
        else:
            item = TwoLineIconListItem(
                text=rtl("مانده‌ای ثبت نشده"),
                secondary_text=rtl("مانده استحقاقی را از دکمه بالا تعریف کنید"),
            )
            item.add_widget(IconLeftWidget(icon="scale-balance"))
            self.leave_bal_list.add_widget(item)

    def _leave_type_options(self):
        try:
            catalog = pr.leave_type_catalog(user=self.current_user)
        except Exception:
            catalog = getattr(pr, "LEAVE_TYPES", {})
        return catalog

    def _show_leave_dialog(self, req=None):
        if not self._allowed("payroll.leave.manage"):
            self._show_message("دسترسی", "مجوز مدیریت مرخصی را ندارید.")
            return
        employees = pr.list_employees(status="active", user=self.current_user)
        if not employees:
            self._show_message("راهنما", "هیچ پرسنل فعالی ثبت نشده است.")
            return
        codes = {e["personnel_code"]: e for e in employees}
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="640dp")
        specs = [
            ("personnel_code", "کد پرسنلی", ""),
            ("leave_type", "نوع: annual/sick/excuse/unpaid/mission/absence", "annual"),
            ("title", "عنوان (اختیاری)", ""),
            ("start_date", "از تاریخ (YYYY-MM-DD)", ""),
            ("end_date", "تا تاریخ (YYYY-MM-DD)", ""),
            ("days", "روز (روزانه)", "", "float"),
            ("hours", "ساعت کل (اختیاری)", "", "float"),
            ("is_hourly", "ساعتی؟ (0/1)", "0", "int"),
            ("reason", "دلیل (اختیاری)", ""),
        ]
        fields = {}
        defaults = {}
        if req:
            defaults = {
                "personnel_code": req.get("personnel_code") or "",
                "leave_type": req.get("leave_type") or "annual",
                "title": req.get("title") or "",
                "start_date": req.get("start_date") or "",
                "end_date": req.get("end_date") or "",
                "days": str(req.get("days") or ""),
                "hours": str(req.get("hours") or ""),
                "is_hourly": "1" if req.get("is_hourly") else "0",
                "reason": req.get("reason") or "",
            }
        for key, hint, default, *rest in specs:
            field = MDTextField(hint_text=rtl(hint), font_name="Vazirmatn", text=defaults.get(key, default))
            if rest:
                field.input_filter = rest[0]
            fields[key] = field
            content.add_widget(field)

        def _save(*_):
            employee = codes.get((fields["personnel_code"].text or "").strip())
            if not employee:
                self._show_message("خطا", "کد پرسنلی معتبر از فهرست پرسنل فعال انتخاب کنید.")
                return
            try:
                data = {
                    "employee_id": employee["id"],
                    "leave_type": (fields["leave_type"].text or "").strip(),
                    "title": fields["title"].text.strip() or None,
                    "start_date": fields["start_date"].text.strip(),
                    "end_date": fields["end_date"].text.strip(),
                    "is_hourly": bool(int(float(fields["is_hourly"].text or 0))),
                    "reason": fields["reason"].text.strip() or None,
                }
                for key in ("days", "hours"):
                    raw = (fields[key].text or "").strip()
                    if raw:
                        data[key] = float(raw)
                if req:
                    pr.update_leave_request(req["id"], data, user=self.current_user)
                else:
                    pr.create_leave_request(data, user=self.current_user)
                dialog.dismiss()
                self._refresh_leave()
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dialog = MDDialog(
            title=rtl("ویرایش درخواست" if req else "درخواست مرخصی/مأموریت"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        dialog.open()

    def _show_leave_detail(self, request_id):
        try:
            req = pr.get_leave_request(request_id, user=self.current_user)
        except Exception as exc:
            self._show_message("خطا", str(exc))
            return
        if not req:
            return
        status = self._LEAVE_STATUS_LABELS.get(req.get("status"), req.get("status"))
        lines = [
            f"پرسنل: {req.get('full_name') or ''} ({req.get('personnel_code') or ''})",
            f"نوع: {req.get('leave_type_label') or req.get('leave_type')}",
            f"عنوان: {req.get('title') or '—'}",
            f"بازه: {req.get('start_date')} تا {req.get('end_date')}",
            f"روز: {req.get('days')} | ساعت: {req.get('hours')}",
            f"وضعیت: {status}",
        ]
        if req.get("reason"):
            lines.append(f"دلیل: {req.get('reason')}")
        if req.get("approved_by"):
            lines.append(f"بررسی‌کننده: {req.get('approved_by')}")
        if req.get("rejection_reason"):
            lines.append(f"دلیل رد: {req.get('rejection_reason')}")

        buttons = [
            MDFlatButton(text=rtl("بستن"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
        ]
        if self._allowed("payroll.leave.manage"):
            if req.get("status") == "pending":
                buttons.insert(0, MDRaisedButton(
                    text=rtl("✅ تأیید"), font_name="Vazirmatn",
                    on_release=lambda *_: (dialog.dismiss(), self._approve_leave(request_id)),
                ))
                buttons.insert(0, MDFlatButton(
                    text=rtl("❌ رد"), font_name="Vazirmatn",
                    on_release=lambda *_: (dialog.dismiss(), self._reject_leave(request_id)),
                ))
                buttons.insert(0, MDFlatButton(
                    text=rtl("🗑 حذف"), font_name="Vazirmatn",
                    on_release=lambda *_: (dialog.dismiss(), self._delete_leave(request_id)),
                ))
                buttons.insert(0, MDFlatButton(
                    text=rtl("✏️ ویرایش"), font_name="Vazirmatn",
                    on_release=lambda *_: (dialog.dismiss(), self._edit_leave(request_id)),
                ))
            elif req.get("status") == "approved":
                buttons.insert(0, MDFlatButton(
                    text=rtl("↩️ لغو"), font_name="Vazirmatn",
                    on_release=lambda *_: (dialog.dismiss(), self._cancel_leave(request_id)),
                ))

        dialog = MDDialog(
            title=rtl("جزئیات درخواست مرخصی"),
            text=rtl("\n".join(lines)),
            buttons=buttons,
        )
        dialog.open()

    def _approve_leave(self, request_id):
        try:
            pr.approve_leave_request(request_id, user=self.current_user)
            self._refresh_leave()
        except Exception as exc:
            self._show_message("خطا", str(exc))

    def _reject_leave(self, request_id):
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="140dp")
        field = MDTextField(hint_text=rtl("دلیل رد (اختیاری)"), font_name="Vazirmatn")
        content.add_widget(field)

        def _save(*_):
            try:
                pr.reject_leave_request(
                    request_id, reason=field.text.strip() or None,
                    user=self.current_user,
                )
                dialog.dismiss()
                self._refresh_leave()
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dialog = MDDialog(
            title=rtl("رد درخواست مرخصی"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("رد درخواست"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        dialog.open()

    def _cancel_leave(self, request_id):
        def _do():
            try:
                pr.cancel_leave_request(request_id, user=self.current_user)
                self._refresh_leave()
            except Exception as exc:
                self._show_message("خطا", str(exc))
        self._confirm_action(
            "لغو درخواست",
            "درخواست لغو شود؟ (در صورت تأیید قبلی، اثر آن بر حضور و مانده برمی‌گردد)",
            _do,
        )

    def _delete_leave(self, request_id):
        def _do():
            try:
                pr.delete_leave_request(request_id, user=self.current_user)
                self._refresh_leave()
            except Exception as exc:
                self._show_message("خطا", str(exc))
        self._confirm_action("حذف درخواست", "درخواست در انتظار حذف شود؟", _do)

    def _edit_leave(self, request_id):
        try:
            req = pr.get_leave_request(request_id, user=self.current_user)
        except Exception as exc:
            self._show_message("خطا", str(exc))
            return
        if req:
            self._show_leave_dialog(req)

    def _show_leave_balance_dialog(self):
        if not self._allowed("payroll.leave.manage"):
            self._show_message("دسترسی", "مجوز مدیریت مرخصی را ندارید.")
            return
        employees = pr.list_employees(status="active", user=self.current_user)
        if not employees:
            self._show_message("راهنما", "هیچ پرسنل فعالی ثبت نشده است.")
            return
        codes = {e["personnel_code"]: e for e in employees}
        catalog = self._leave_type_options()
        balance_types = [k for k, s in catalog.items() if s.get("balance")]
        if not balance_types:
            self._show_message("خطا", "نوع مرخصی معتبری یافت نشد.")
            return
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="300dp")
        specs = [
            ("personnel_code", "کد پرسنلی", ""),
            ("leave_type", "نوع: " + "/".join(balance_types), balance_types[0]),
            ("year", "سال شمسی (خالی = جاری)", "", "int"),
            ("entitled_days", "روزهای استحقاقی", "0", "float"),
        ]
        fields = {}
        for key, hint, default, *rest in specs:
            field = MDTextField(hint_text=rtl(hint), font_name="Vazirmatn", text=default)
            if rest:
                field.input_filter = rest[0]
            fields[key] = field
            content.add_widget(field)

        def _save(*_):
            employee = codes.get((fields["personnel_code"].text or "").strip())
            if not employee:
                self._show_message("خطا", "کد پرسنلی معتبر انتخاب کنید.")
                return
            try:
                year_text = (fields["year"].text or "").strip()
                pr.set_leave_balance(
                    {
                        "employee_id": employee["id"],
                        "leave_type": (fields["leave_type"].text or "").strip(),
                        "year": int(year_text) if year_text else None,
                        "entitled_days": float(fields["entitled_days"].text or 0),
                    },
                    user=self.current_user,
                )
                dialog.dismiss()
                self._refresh_leave()
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dialog = MDDialog(
            title=rtl("مانده استحقاقی مرخصی"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        dialog.open()

    # ------------------------------------------------------------------
    # تب کارگاه‌ها، ردیف‌های پیمان و تخصیص کارکنان
    # ------------------------------------------------------------------
    def _build_workshops_tab(self):
        tab = TabItem(title=rtl("کارگاه و پیمان"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="16dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        if self._allowed("payroll.workshops.manage"):
            row = MDBoxLayout(orientation="horizontal", spacing="8dp", size_hint_y=None, height="52dp")
            row.add_widget(self._make_button("🏭 کارگاه جدید", self._show_workshop_dialog))
            row.add_widget(self._make_button("📄 ردیف پیمان", self._show_contract_dialog))
            box.add_widget(row)
            row2 = MDBoxLayout(orientation="horizontal", spacing="8dp", size_hint_y=None, height="52dp")
            row2.add_widget(self._make_button("👷 تخصیص پرسنل", self._show_assignment_dialog))
            row2.add_widget(self._make_button("📊 گزارش هزینه", self._show_workshop_report))
            box.add_widget(row2)

        self.ws_title = MDLabel(
            text=rtl("کارگاه‌ها"), font_name="Vazirmatn",
            font_style="H6", size_hint_y=None, height="30dp",
        )
        box.add_widget(self.ws_title)
        self.ws_list = MDList()
        box.add_widget(self.ws_list)

        self.contract_title = MDLabel(
            text=rtl("ردیف‌های پیمان"), font_name="Vazirmatn",
            font_style="H6", size_hint_y=None, height="30dp",
        )
        box.add_widget(self.contract_title)
        self.contract_list = MDList()
        box.add_widget(self.contract_list)

        self.assign_title = MDLabel(
            text=rtl("تخصیص کارکنان"), font_name="Vazirmatn",
            font_style="H6", size_hint_y=None, height="30dp",
        )
        box.add_widget(self.assign_title)
        self.assign_list = MDList()
        box.add_widget(self.assign_list)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self._add_tab(tab)

    def _refresh_workshops(self):
        for attr in ("ws_list", "contract_list", "assign_list"):
            if not hasattr(self, attr):
                return
            getattr(self, attr).clear_widgets()

        workshops = pr.list_workshops(user=self.current_user)
        if not workshops:
            item = TwoLineIconListItem(
                text=rtl("کارگاهی تعریف نشده"),
                secondary_text=rtl("برای افزودن از دکمه بالا استفاده کنید"),
            )
            item.add_widget(IconLeftWidget(icon="factory"))
            self.ws_list.add_widget(item)
        for w in workshops[:100]:
            status = "فعال" if w.get("status") == "active" else "غیرفعال"
            item = TwoLineIconListItem(
                text=rtl(f"{w.get('title')} ({w.get('code') or '—'})"),
                secondary_text=rtl(f"{w.get('location') or '—'} | {w.get('manager_name') or '—'} | {status}"),
            )
            item.add_widget(IconLeftWidget(icon="factory"))
            self.ws_list.add_widget(item)

        contracts = pr.list_contract_items(user=self.current_user)
        if not contracts:
            item = TwoLineIconListItem(
                text=rtl("ردیف پیمانی ثبت نشده"),
                secondary_text=rtl(""),
            )
            item.add_widget(IconLeftWidget(icon="file-document-outline"))
            self.contract_list.add_widget(item)
        for c in contracts[:100]:
            item = TwoLineIconListItem(
                text=rtl(f"{c.get('title')} | {c.get('workshop_title') or '—'}"),
                secondary_text=rtl(
                    f"مقدار: {c.get('quantity') or 0:,.0f} | فی: {c.get('unit_price') or 0:,.0f} | جمع: {c.get('total_amount') or 0:,.0f}"
                ),
            )
            item.add_widget(IconLeftWidget(icon="file-document-outline"))
            self.contract_list.add_widget(item)

        assignments = pr.list_work_assignments(user=self.current_user)
        if not assignments:
            item = TwoLineIconListItem(
                text=rtl("تخصیصی ثبت نشده"),
                secondary_text=rtl(""),
            )
            item.add_widget(IconLeftWidget(icon="account-hard-hat"))
            self.assign_list.add_widget(item)
        for a in assignments[:100]:
            status = "باز" if a.get("is_open") else "پایان‌یافته"
            item = TwoLineIconListItem(
                text=rtl(f"{a.get('employee_name') or '—'} | {a.get('workshop_title') or '—'}"),
                secondary_text=rtl(
                    f"{a.get('start_date')} تا {a.get('end_date') or '—'} | {a.get('allocation_percent') or 0}% | {status}"
                ),
            )
            item.add_widget(IconLeftWidget(icon="account-hard-hat"))
            self.assign_list.add_widget(item)

    def _show_workshop_dialog(self):
        f_title = MDTextField(hint_text=rtl("عنوان کارگاه *"), font_name="Vazirmatn")
        f_code = MDTextField(hint_text=rtl("کد کارگاه (اختیاری)"), font_name="Vazirmatn")
        f_location = MDTextField(hint_text=rtl("محل"), font_name="Vazirmatn")
        f_manager = MDTextField(hint_text=rtl("مدیر کارگاه"), font_name="Vazirmatn")

        def _save(*_):
            try:
                pr.save_workshop(
                    {
                        "title": f_title.text.strip(),
                        "code": f_code.text.strip(),
                        "location": f_location.text.strip(),
                        "manager_name": f_manager.text.strip(),
                    },
                    user=self.current_user,
                )
                dialog.dismiss()
                self._refresh_workshops()
                self._show_message("موفقیت", "کارگاه ثبت شد.")
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dialog = MDDialog(
            title=rtl("کارگاه جدید"),
            text="",
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        dialog.add_widget(f_title)
        dialog.add_widget(f_code)
        dialog.add_widget(f_location)
        dialog.add_widget(f_manager)
        dialog.open()

    def _show_contract_dialog(self):
        workshops = pr.list_workshops(user=self.current_user)
        if not workshops:
            self._show_message("اطلاع", "ابتدا یک کارگاه تعریف کنید.")
            return
        f_ws = MDTextField(hint_text=rtl("کارگاه: " + " | ".join(w["title"] for w in workshops[:5])), font_name="Vazirmatn")
        f_title = MDTextField(hint_text=rtl("عنوان ردیف پیمان *"), font_name="Vazirmatn")
        f_contract_no = MDTextField(hint_text=rtl("شماره قرارداد"), font_name="Vazirmatn")
        f_qty = MDTextField(hint_text=rtl("مقدار"), font_name="Vazirmatn", input_filter="float")
        f_price = MDTextField(hint_text=rtl("فی"), font_name="Vazirmatn", input_filter="float")
        f_start = MDTextField(hint_text=rtl("تاریخ شروع (YYYY-MM-DD)"), font_name="Vazirmatn")
        f_end = MDTextField(hint_text=rtl("تاریخ پایان"), font_name="Vazirmatn")

        def _save(*_):
            try:
                ws = next(w for w in workshops if w["title"] in f_ws.text)
                pr.save_contract_item(
                    {
                        "workshop_id": ws["id"],
                        "title": f_title.text.strip(),
                        "contract_no": f_contract_no.text.strip(),
                        "quantity": float(f_qty.text or 0),
                        "unit_price": float(f_price.text or 0),
                        "start_date": f_start.text.strip() or None,
                        "end_date": f_end.text.strip() or None,
                    },
                    user=self.current_user,
                )
                dialog.dismiss()
                self._refresh_workshops()
                self._show_message("موفقیت", "ردیف پیمان ثبت شد.")
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dialog = MDDialog(
            title=rtl("ردیف پیمان جدید"),
            text=rtl("در فیلد کارگاه، عنوان کارگاه مورد نظر را بنویسید."),
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        for w in (f_ws, f_title, f_contract_no, f_qty, f_price, f_start, f_end):
            dialog.add_widget(w)
        dialog.open()

    def _show_assignment_dialog(self):
        employees = pr.list_employees(status="active", user=self.current_user)
        workshops = pr.list_workshops(user=self.current_user)
        if not employees or not workshops:
            self._show_message("اطلاع", "ابتدا پرسنل و کارگاه تعریف کنید.")
            return
        f_emp = MDTextField(
            hint_text=rtl("پرسنل: " + " | ".join(
                f"{e.get('full_name')} ({e.get('personnel_code')})" for e in employees[:5]
            )),
            font_name="Vazirmatn",
        )
        f_ws = MDTextField(
            hint_text=rtl("کارگاه: " + " | ".join(w["title"] for w in workshops[:5])),
            font_name="Vazirmatn",
        )
        f_start = MDTextField(hint_text=rtl("تاریخ شروع (YYYY-MM-DD) *"), font_name="Vazirmatn")
        f_end = MDTextField(hint_text=rtl("تاریخ پایان (اختیاری)"), font_name="Vazirmatn")
        f_pct = MDTextField(hint_text=rtl("درصد تخصیص"), font_name="Vazirmatn", text="100", input_filter="float")

        def _save(*_):
            try:
                emp = next(e for e in employees if e["personnel_code"] in f_emp.text or e.get("full_name") in f_emp.text)
                ws = next(w for w in workshops if w["title"] in f_ws.text)
                pr.assign_work(
                    {
                        "employee_id": emp["id"],
                        "workshop_id": ws["id"],
                        "start_date": f_start.text.strip(),
                        "end_date": f_end.text.strip() or None,
                        "allocation_percent": float(f_pct.text or 100),
                    },
                    user=self.current_user,
                )
                dialog.dismiss()
                self._refresh_workshops()
                self._show_message("موفقیت", "تخصیص پرسنل ثبت شد.")
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dialog = MDDialog(
            title=rtl("تخصیص پرسنل"),
            text=rtl("نام پرسنل و عنوان کارگاه را در فیلدها بنویسید."),
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("ثبت"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        for w in (f_emp, f_ws, f_start, f_end, f_pct):
            dialog.add_widget(w)
        dialog.open()

    def _show_workshop_report(self):
        workshops = pr.list_workshops(user=self.current_user)
        ws_labels = ["همه"] + [w["title"] for w in workshops]
        f_ws = MDTextField(
            hint_text=rtl("کارگاه: " + " | ".join(ws_labels[:6])),
            font_name="Vazirmatn",
        )
        f_year = MDTextField(hint_text=rtl("سال (مثلاً 1403)"), font_name="Vazirmatn", input_filter="int")
        f_month = MDTextField(hint_text=rtl("ماه (۱ تا ۱۲)"), font_name="Vazirmatn", input_filter="int")

        def _show(*_):
            try:
                ws = next((w for w in workshops if w["title"] in f_ws.text), None)
                report = pr.workshop_payroll_report(
                    workshop_id=ws["id"] if ws else None,
                    year=int(f_year.text), month=int(f_month.text),
                    user=self.current_user,
                )
                msg = (
                    f"جمع ناخالص: {report['total_gross']:,.0f}\n"
                    f"جمع خالص: {report['total_net']:,.0f}\n"
                    f"تعداد فیش‌ها: {len(report['rows'])}"
                )
            except Exception as exc:
                self._show_message("خطا", str(exc))
                return
            dialog.dismiss()
            self._show_message("گزارش هزینه حقوق", msg)

        dialog = MDDialog(
            title=rtl("گزارش هزینه حقوق کارگاه"),
            text="",
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
                MDRaisedButton(text=rtl("نمایش"), font_name="Vazirmatn", on_release=_show),
            ],
        )
        dialog.add_widget(f_ws)
        dialog.add_widget(f_year)
        dialog.add_widget(f_month)
        dialog.open()

    # ------------------------------------------------------------------
    # پرونده پرسنلی: قرارداد، احکام، تحت تکفل، سوابق
    # ------------------------------------------------------------------
    def _show_personnel_file_dialog(self, employee):
        emp_id = employee["id"]
        try:
            summary = pr.personnel_file_summary(emp_id, user=self.current_user)
        except Exception as exc:
            self._show_message("خطا", str(exc))
            return
        name = employee.get("full_name") or ""
        lines = [
            f"پرسنل: {name} ({employee.get('personnel_code')})",
            f"سمت: {employee.get('job_title') or '—'}",
            f"قراردادها: {len(summary['contracts'])}",
            f"احکام: {len(summary['decrees'])}",
            f"افراد تحت تکفل: {len(summary['dependents'])}",
            f"سوابق استخدامی: {len(summary['history'])}",
            f"تخصیص کارگاه: {len(summary['work_assignments'])}",
            f"درخواست‌های مرخصی: {len(summary['leave_requests'])}",
            f"وام‌ها: {len(summary['loans'])}",
        ]
        buttons = [
            MDFlatButton(text=rtl("بستن"), font_name="Vazirmatn", on_release=lambda *_: dialog.dismiss()),
        ]
        if self._allowed("payroll.employees.manage"):
            buttons.insert(0, MDFlatButton(
                text=rtl("➕ افزودن"), font_name="Vazirmatn",
                on_release=lambda *_: self._personnel_add_dialog(emp_id, dialog),
            ))
        dialog = MDDialog(
            title=rtl("پرونده پرسنلی"),
            text=rtl("\n".join(lines)),
            buttons=buttons,
        )
        dialog.open()

    def _personnel_add_dialog(self, employee_id, parent_dialog=None):
        choices = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None)
        choices.add_widget(MDLabel(text=rtl("نوع رکورد را انتخاب کنید:"), font_name="Vazirmatn"))
        kinds = [
            ("قرارداد", "contract"), ("حکم کارگزینی", "decree"),
            ("فرد تحت تکفل", "dependent"), ("رویداد سابقه", "history"),
            ("مزیت (عیدی/سنوات/اولاد)", "benefit"),
            ("معافیت مالیاتی", "tax_exemption"),
            ("تسویه‌حساب", "settlement"),
        ]
        for label, kind in kinds:
            choices.add_widget(self._make_button(label, lambda k=kind: self._personnel_kind_dialog(employee_id, k)))
        dlg = MDDialog(
            title=rtl("افزودن به پرونده پرسنلی"),
            text="",
            buttons=[MDFlatButton(text=rtl("بستن"), font_name="Vazirmatn", on_release=lambda *_: dlg.dismiss())],
        )
        dlg.add_widget(choices)
        dlg.open()

    def _personnel_kind_dialog(self, employee_id, kind):
        specs = {
            "contract": [
                ("contract_type", "نوع (permanent/temporary/part_time/project/other)", "permanent"),
                ("start_date", "شروع (YYYY-MM-DD)", ""),
                ("job_title", "سمت", ""),
            ],
            "decree": [
                ("decree_type", "نوع حکم", "other"),
                ("title", "عنوان *", ""),
                ("effective_date", "تاریخ اجرا (YYYY-MM-DD)", ""),
            ],
            "dependent": [
                ("full_name", "نام *", ""),
                ("relation", "نسبت (spouse/child/...)", "child"),
            ],
            "history": [
                ("event_type", "نوع رویداد", "other"),
                ("title", "عنوان *", ""),
                ("event_date", "تاریخ (YYYY-MM-DD)", ""),
            ],
            "benefit": [
                ("kind", "نوع (eidi/seniority/child_allowance)", "eidi"),
                ("year", "سال (شمسی)", "1403"),
                ("months_worked", "ماه کارکرد (اختیاری)", ""),
            ],
            "tax_exemption": [
                ("exemption_type", "نوع معافیت", "other"),
                ("title", "عنوان", ""),
                ("amount", "مبلغ ماهانه", "0"),
            ],
            "settlement": [
                ("settlement_date", "تاریخ تسویه (YYYY-MM-DD)", ""),
                ("status", "وضعیت (draft/paid)", "draft"),
            ],
        }
        fields = {}
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None)
        for key, hint, default in specs[kind]:
            f = MDTextField(hint_text=rtl(hint), font_name="Vazirmatn", text=default)
            fields[key] = f
            content.add_widget(f)

        def _save(*_):
            try:
                data = {k: f.text.strip() for k, f in fields.items()}
                data["employee_id"] = employee_id
                if kind == "contract":
                    if not data.get("start_date"):
                        data.pop("start_date", None)
                    pr.save_employee_contract(data, user=self.current_user)
                elif kind == "decree":
                    data["record_history"] = True
                    if not data.get("effective_date"):
                        data.pop("effective_date", None)
                    pr.save_employee_decree(data, user=self.current_user)
                elif kind == "dependent":
                    pr.save_employee_dependent(data, user=self.current_user)
                elif kind == "history":
                    if not data.get("event_date"):
                        data.pop("event_date", None)
                    pr.add_employee_history(data, user=self.current_user)
                elif kind == "benefit":
                    mw = data.pop("months_worked", "")
                    result = pr.run_benefit_calculation(
                        data.pop("kind"), employee_id,
                        int(data.pop("year") or 1403),
                        months_worked=float(mw) if mw else None,
                        user=self.current_user,
                    )
                    dlg.dismiss()
                    self._show_message("نتیجه محاسبه", f"مبلغ: {result['amount']:,.0f}")
                    return
                elif kind == "tax_exemption":
                    data["amount"] = float(data.get("amount") or 0)
                    data["employee_id"] = employee_id
                    pr.save_tax_exemption(data, user=self.current_user)
                elif kind == "settlement":
                    calc = pr.calculate_settlement(
                        employee_id,
                        settlement_date=data.get("settlement_date") or None,
                        user=self.current_user,
                    )
                    pr.save_settlement(
                        {
                            "employee_id": employee_id,
                            "settlement_date": data.get("settlement_date") or None,
                            "total_amount": calc["total_amount"],
                            "breakdown": calc["breakdown"],
                            "status": data.get("status") or "draft",
                        },
                        user=self.current_user,
                    )
                    dlg.dismiss()
                    self._show_message("تسویه‌حساب", f"مبلغ کل: {calc['total_amount']:,.0f}")
                    return
                dlg.dismiss()
                self._show_message("موفقیت", "ثبت شد.")
            except Exception as exc:
                self._show_message("خطا", str(exc))

        dlg = MDDialog(
            title=rtl("ثبت رکورد پرونده"),
            text="",
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dlg.dismiss()),
                MDRaisedButton(text=rtl("ذخیره"), font_name="Vazirmatn", on_release=_save),
            ],
        )
        dlg.add_widget(content)
        dlg.open()


    def _mobile_export(self, kind):
        f_year = MDTextField(hint_text=rtl("سال (مثلاً 1403)"), font_name="Vazirmatn", input_filter="int")
        f_month = MDTextField(hint_text=rtl("ماه (۱ تا ۱۲)"), font_name="Vazirmatn", input_filter="int")

        def _run(*_):
            try:
                year = int(f_year.text)
                month = int(f_month.text) if f_month.text.strip() else None
                if kind == "bank":
                    res = pr.export_bank_file(year, month, user=self.current_user)
                    msg = f"فایل ذخیره شد:\n{res['path']}"
                elif kind == "insurance":
                    rep = pr.insurance_report(year, month, user=self.current_user)
                    msg = f"جمع بیمه: {rep['total_insurance']:,.0f}"
                elif kind == "tax":
                    rep = pr.tax_report(year, month=month, user=self.current_user)
                    msg = f"جمع مالیات: {rep['total_tax']:,.0f}"
                else:
                    res = pr.export_tax_report_csv(year, month=month, user=self.current_user)
                    msg = f"فایل ذخیره شد:\n{res['path']}"
            except Exception as exc:
                self._show_message("خطا", str(exc))
                return
            dlg.dismiss()
            self._show_message("خروجی مالی", msg)

        dlg = MDDialog(
            title=rtl("خروجی مالی"),
            text="",
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: dlg.dismiss()),
                MDRaisedButton(text=rtl("اجرا"), font_name="Vazirmatn", on_release=_run),
            ],
        )
        dlg.add_widget(f_year)
        dlg.add_widget(f_month)
        dlg.open()
