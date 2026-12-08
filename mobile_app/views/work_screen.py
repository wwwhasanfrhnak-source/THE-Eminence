"""مدیریت کار، پروژه‌ها، تقویم شمسی، گزارشات، تسک‌ها، ساعات کار، تایمر، مصالح و مرکز تاییدات."""

import jdatetime
import math
from datetime import datetime
from kivy.uix.scrollview import ScrollView
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDFlatButton, MDRaisedButton
from kivymd.uix.card import MDCard
from core.zoom import ZoomDialog as MDDialog
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.list import MDList, TwoLineIconListItem, IconLeftWidget
from kivymd.uix.screen import MDScreen
from kivymd.uix.tab import MDTabsBase, MDTabs
from kivymd.uix.textfield import MDTextField

import database
from views.projects_screen import ProjectsPanel
from core.calendar_logic import get_today_jalali, get_month_days, get_month_name, get_month_events
from core.notifications import add_notification
from core.timer import start_timer_session, get_active_session, stop_timer_session, update_timer_ping
from rtl import rtl


class TabItem(MDBoxLayout, MDTabsBase):
    pass


class WorkPanel(MDBoxLayout):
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

        self._build_timer_tab()
        self._build_projects_tab()
        self._build_calendar_tab()
        self._build_reports_tab()
        self._build_tasks_tab()
        self._build_timesheets_tab()
        self._build_requests_tab()
        self._build_expenses_tab()
        self._build_messages_tab()
        self._build_approvals_tab()

    def refresh(self):
        self._refresh_action_permissions()
        self._refresh_timer_state()
        self.projects_panel.refresh()
        self._refresh_calendar()
        self._refresh_reports()
        self._refresh_tasks()
        self._refresh_timesheets()
        self._refresh_requests()
        self._refresh_expenses()
        self._refresh_messages()
        self._refresh_approvals()

    def _allowed(self, permission):
        from kivy.app import App

        app = App.get_running_app()
        return bool(
            app
            and hasattr(app, "has_permission")
            and app.has_permission(permission)
        )

    def _require_permission(self, permission):
        if self._allowed(permission):
            return True
        self._show_error("مجوز لازم برای این عملیات را ندارید.")
        return False

    def _refresh_action_permissions(self):
        action_permissions = (
            ("btn_start_timer", "timer.use"),
            ("btn_stop_timer", "timer.use"),
            ("btn_new_report", "reports.create"),
            ("btn_new_task", "tasks.create"),
            ("btn_new_timesheet", "timesheets.create"),
            ("btn_new_request", "requests.create"),
            ("btn_new_expense", "finance.expense.create"),
        )
        for attribute, permission in action_permissions:
            button = getattr(self, attribute, None)
            if button is not None:
                button.disabled = not self._allowed(permission)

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

    def _project_selector(self):
        selected = {"id": None}
        label = MDLabel(
            text=rtl("پروژه‌ای انتخاب نشده"),
            font_name="Vazirmatn",
            halign="right",
        )
        row = MDBoxLayout(
            orientation="horizontal",
            spacing="8dp",
            size_hint_y=None,
            height="48dp",
        )
        choose_button = MDFlatButton(
            text=rtl("انتخاب پروژه"),
            font_name="Vazirmatn",
            on_release=lambda *_: self._choose_project(selected, label),
        )
        row.add_widget(label)
        row.add_widget(choose_button)
        return row, selected

    def _choose_project(self, selected, label):
        if not self._require_permission("projects.view"):
            return
        try:
            projects = database.list_projects(limit=500)
            if not projects:
                raise ValueError("ابتدا یک پروژه ایجاد کنید.")
        except Exception as exc:
            self._show_error(exc)
            return

        project_list = MDList()
        scroll = ScrollView(size_hint=(1, None), height="300dp")
        scroll.add_widget(project_list)
        holder = {}

        for project in projects:
            item = TwoLineIconListItem(
                text=rtl(project["name"]),
                secondary_text=rtl(
                    "شناسه {} — {}".format(
                        project["id"], project.get("customer") or "بدون مشتری"
                    )
                ),
            )

            def choose(*_args, row=project):
                selected["id"] = row["id"]
                label.text = rtl("{} (#{})".format(row["name"], row["id"]))
                holder["dialog"].dismiss()

            item.bind(on_release=choose)
            project_list.add_widget(item)

        holder["dialog"] = MDDialog(
            title=rtl("انتخاب پروژه"),
            type="custom",
            content_cls=scroll,
            buttons=[
                MDFlatButton(
                    text=rtl("بستن"),
                    font_name="Vazirmatn",
                    on_release=lambda *_: holder["dialog"].dismiss(),
                )
            ],
        )
        holder["dialog"].open()

    def _build_projects_tab(self):
        tab = TabItem(title=rtl("پروژه‌ها"))
        self.projects_panel = ProjectsPanel()
        tab.add_widget(self.projects_panel)
        self.tabs.add_widget(tab)

    # ------------------------------------------------------------------
    # 1) تایمر کار
    # ------------------------------------------------------------------
    def _build_timer_tab(self):
        tab = TabItem(title=rtl("تایمر"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="14dp", padding="16dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        card = MDCard(
            orientation="vertical",
            size_hint=(1, None),
            height="220dp",
            padding="16dp",
            spacing="10dp",
            radius=[16, 16, 16, 16],
            elevation=0,
            md_bg_color=self.colors.get("card", (1, 1, 1, 1)),
        )
        card.add_widget(MDLabel(text=rtl("تایمر ثبت خودکار کارکرد"), font_name="Vazirmatn", font_style="H6", halign="right", size_hint_y=None, height="32dp"))

        self.timer_status_label = MDLabel(text=rtl("تایمر غیرفعال است."), font_name="Vazirmatn", font_style="Subtitle1", halign="center", theme_text_color="Secondary", size_hint_y=None, height="40dp")
        card.add_widget(self.timer_status_label)

        row = MDBoxLayout(spacing="12dp", size_hint_y=None, height="50dp")
        self.btn_start_timer = MDRaisedButton(text=rtl("شروع کار"), font_name="Vazirmatn", size_hint=(0.5, 1), md_bg_color=self.colors.get("accent"), on_release=self._start_timer)
        self.btn_stop_timer = MDRaisedButton(text=rtl("پایان کار"), font_name="Vazirmatn", size_hint=(0.5, 1), md_bg_color=self.colors.get("danger", (0.86, 0.20, 0.25, 1)), on_release=self._stop_timer)
        row.add_widget(self.btn_start_timer)
        row.add_widget(self.btn_stop_timer)
        card.add_widget(row)

        box.add_widget(card)
        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _refresh_timer_state(self):
        if not self._allowed("timer.use"):
            self.timer_status_label.text = rtl("مجوز استفاده از تایمر را ندارید.")
            self.btn_start_timer.disabled = True
            self.btn_stop_timer.disabled = True
            return
        try:
            with database.get_connection() as conn:
                sess = get_active_session(conn, self.current_user.get("username", ""))
                if sess:
                    start_t = sess.get("login_at", "")[:16].replace("T", " ")
                    self.timer_status_label.text = rtl(f"تایمر فعال — زمان شروع: {start_t}")
                    self.btn_start_timer.disabled = True
                    self.btn_stop_timer.disabled = False
                else:
                    self.timer_status_label.text = rtl("تایمر متوقف است.")
                    self.btn_start_timer.disabled = False
                    self.btn_stop_timer.disabled = True
        except Exception as exc:
            self._show_error(exc)

    def _start_timer(self, *_args):
        if not self._require_permission("timer.use"):
            return
        try:
            with database.get_connection() as conn:
                start_timer_session(conn, self.current_user.get("username", ""))
            self._refresh_timer_state()
        except Exception as exc:
            self._show_error(exc)

    def _stop_timer(self, *_args):
        if not self._require_permission("timer.use"):
            return
        try:
            with database.get_connection() as conn:
                hours = stop_timer_session(conn, self.current_user.get("username", ""))
            self.timer_status_label.text = rtl(f"ثبت شد: {hours:.2f} ساعت کارکرد")
            self._refresh_timer_state()
        except Exception as exc:
            self._show_error(exc)

    # ------------------------------------------------------------------
    # 2) تقویم شمسی کارگاه
    # ------------------------------------------------------------------
    def _build_calendar_tab(self):
        tab = TabItem(title=rtl("تقویم"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="10dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        j_today = get_today_jalali()
        header = MDLabel(
            text=rtl(f"امروز: {j_today.day} {get_month_name(j_today.month)} {j_today.year}"),
            font_name="Vazirmatn", font_style="H6", halign="center",
            theme_text_color="Custom", text_color=self.colors.get("accent"),
            size_hint_y=None, height="36dp"
        )
        box.add_widget(header)

        self.cal_list = MDList()
        box.add_widget(self.cal_list)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _refresh_calendar(self):
        self.cal_list.clear_widgets()
        j_today = get_today_jalali()
        try:
            events = get_month_events(j_today.year, j_today.month)
            if not events:
                self.cal_list.add_widget(TwoLineIconListItem(text=rtl("هیچ رویدادی ثبت نشده است."), secondary_text=rtl("گزارش‌ها و تسک‌های شما اینجا ظاهر می‌شوند.")))
            else:
                for date_str, ev_list in list(events.items())[:15]:
                    for ev_type, ev_title, _color in ev_list:
                        item = TwoLineIconListItem(
                            text=rtl(f"{ev_type}: {ev_title}"),
                            secondary_text=rtl(f"تاریخ: {date_str}"),
                        )
                        item.add_widget(IconLeftWidget(icon="calendar-check"))
                        self.cal_list.add_widget(item)
        except Exception as exc:
            self._show_error(exc)

    # ------------------------------------------------------------------
    # 3) گزارش‌ها
    # ------------------------------------------------------------------
    def _build_reports_tab(self):
        tab = TabItem(title=rtl("گزارش‌ها"))
        box = MDBoxLayout(orientation="vertical", spacing="8dp", padding="12dp")

        self.btn_new_report = MDRaisedButton(text=rtl("+ ثبت گزارش جدید"), font_name="Vazirmatn", size_hint=(1, None), height="44dp", md_bg_color=self.colors.get("accent"), on_release=self._dialog_new_report)
        box.add_widget(self.btn_new_report)

        scroll = ScrollView(bar_width="0dp")
        self.reports_list = MDList()
        scroll.add_widget(self.reports_list)
        box.add_widget(scroll)

        tab.add_widget(box)
        self.tabs.add_widget(tab)

    def _refresh_reports(self):
        self.reports_list.clear_widgets()
        username = self.current_user.get("username", "")
        view_all = self._allowed("reports.view")
        if not view_all and not self._allowed("reports.create"):
            self.reports_list.add_widget(
                TwoLineIconListItem(text=rtl("مجوز مشاهده گزارش‌ها را ندارید."))
            )
            return
        try:
            reps = database.list_reports(limit=50)
            if not view_all:
                reps = [r for r in reps if r.get("author") == username]
            if not reps:
                self.reports_list.add_widget(TwoLineIconListItem(text=rtl("گزارشی ثبت نشده است.")))
            for r in reps:
                st = "تاییدشده" if r["status"] == "approved" else ("ردشده" if r["status"] == "rejected" else "در انتظار تایید")
                item = TwoLineIconListItem(
                    text=rtl(f"{r['title']} ({r['hours']} ساعت)"),
                    secondary_text=rtl(f"نویسنده: {r['author']} | وضعیت: {st}"),
                )
                icon_name = "checkbox-marked-circle" if r["status"] == "approved" else ("close-circle" if r["status"] == "rejected" else "clock-outline")
                item.add_widget(IconLeftWidget(icon=icon_name))
                self.reports_list.add_widget(item)
        except Exception as exc:
            self._show_error(exc)

    def _dialog_new_report(self, *_args):
        if not self._require_permission("reports.create"):
            return
        title_f = MDTextField(hint_text=rtl("عنوان گزارش"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        desc_f = MDTextField(hint_text=rtl("توضیحات کار"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        hours_f = MDTextField(text="2.0", hint_text=rtl("ساعات کار"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")

        project_row, project = self._project_selector()
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="250dp")
        content.add_widget(project_row)
        content.add_widget(title_f)
        content.add_widget(desc_f)
        content.add_widget(hours_f)

        holder = {}
        def save(*_a):
            try:
                t = title_f.text.strip()
                h = float(hours_f.text or 0)
                if (
                    not t
                    or project["id"] is None
                    or not math.isfinite(h)
                    or not 0 < h <= 24
                ):
                    raise ValueError("پروژه، عنوان و ساعات معتبر (بیشتر از صفر و حداکثر ۲۴) الزامی است.")
                database.create_report(
                    project["id"],
                    self.current_user.get("username", "user"),
                    t,
                    desc_f.text.strip(),
                    h,
                )
                self._refresh_reports()
                holder["d"].dismiss()
            except Exception as exc:
                self._show_error(exc)

        dialog = MDDialog(
            title=rtl("ثبت گزارش روزانه"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("ثبت"), font_name="Vazirmatn", md_bg_color=self.colors.get("accent"), on_release=save),
            ]
        )
        holder["d"] = dialog
        dialog.open()

    # ------------------------------------------------------------------
    # 4) تسک‌ها
    # ------------------------------------------------------------------
    def _build_tasks_tab(self):
        tab = TabItem(title=rtl("تسک‌ها"))
        box = MDBoxLayout(orientation="vertical", spacing="8dp", padding="12dp")

        self.btn_new_task = MDRaisedButton(text=rtl("+ ایجاد تسک جدید"), font_name="Vazirmatn", size_hint=(1, None), height="44dp", md_bg_color=self.colors.get("accent"), on_release=self._dialog_new_task)
        box.add_widget(self.btn_new_task)

        scroll = ScrollView(bar_width="0dp")
        self.tasks_list = MDList()
        scroll.add_widget(self.tasks_list)
        box.add_widget(scroll)

        tab.add_widget(box)
        self.tabs.add_widget(tab)

    def _refresh_tasks(self):
        self.tasks_list.clear_widgets()
        username = self.current_user.get("username", "")
        view_all = self._allowed("tasks.view")
        if not view_all and not self._allowed("tasks.create"):
            self.tasks_list.add_widget(
                TwoLineIconListItem(text=rtl("مجوز مشاهده وظایف را ندارید."))
            )
            return
        try:
            tasks = database.list_tasks(limit=50)
            if not view_all:
                tasks = [
                    task
                    for task in tasks
                    if task.get("created_by") == username
                    or task.get("assigned_to") == username
                ]
            if not tasks:
                self.tasks_list.add_widget(TwoLineIconListItem(text=rtl("تسکی وجود ندارد.")))
            for t in tasks:
                prio = database.TASK_PRIORITIES.get(t.get("priority", "medium"), "متوسط")
                st = "تکمیل‌شده" if t.get("status") == "completed" else "در حال انجام"
                item = TwoLineIconListItem(
                    text=rtl(f"{t['title']} [اولویت: {prio}]"),
                    secondary_text=rtl(f"مسئول: {t.get('assigned_to') or 'نامشخص'} | وضعیت: {st}"),
                )
                icon = "checkbox-marked-outline" if t.get("status") == "completed" else "checkbox-blank-outline"
                item.add_widget(IconLeftWidget(icon=icon))
                self.tasks_list.add_widget(item)
        except Exception as exc:
            self._show_error(exc)

    def _dialog_new_task(self, *_args):
        if not self._require_permission("tasks.create"):
            return
        title_f = MDTextField(hint_text=rtl("عنوان تسک"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        assigned_f = MDTextField(hint_text=rtl("واگذاری به (نام کاربری)"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        project_row, project = self._project_selector()
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="180dp")
        content.add_widget(project_row)
        content.add_widget(title_f)
        content.add_widget(assigned_f)

        holder = {}
        def save(*_a):
            try:
                t = title_f.text.strip()
                if not t or project["id"] is None:
                    raise ValueError("پروژه و عنوان وظیفه الزامی است.")
                database.create_task(
                    project["id"],
                    t,
                    assigned_to=assigned_f.text.strip(),
                    created_by=self.current_user.get("username", ""),
                )
                self._refresh_tasks()
                holder["d"].dismiss()
            except Exception as exc:
                self._show_error(exc)

        dialog = MDDialog(
            title=rtl("ایجاد تسک جدید"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("ایجاد"), font_name="Vazirmatn", md_bg_color=self.colors.get("accent"), on_release=save),
            ]
        )
        holder["d"] = dialog
        dialog.open()

    # ------------------------------------------------------------------
    # 5) ساعات کارکرد
    # ------------------------------------------------------------------
    def _build_timesheets_tab(self):
        tab = TabItem(title=rtl("کارکرد"))
        box = MDBoxLayout(orientation="vertical", spacing="8dp", padding="12dp")

        self.btn_new_timesheet = MDRaisedButton(text=rtl("+ ثبت کارکرد دستی"), font_name="Vazirmatn", size_hint=(1, None), height="44dp", md_bg_color=self.colors.get("accent"), on_release=self._dialog_new_timesheet)
        box.add_widget(self.btn_new_timesheet)

        scroll = ScrollView(bar_width="0dp")
        self.ts_list = MDList()
        scroll.add_widget(self.ts_list)
        box.add_widget(scroll)

        tab.add_widget(box)
        self.tabs.add_widget(tab)

    def _refresh_timesheets(self):
        self.ts_list.clear_widgets()
        username = self.current_user.get("username", "")
        view_all = self._allowed("timesheets.view")
        if not view_all and not self._allowed("timesheets.create"):
            self.ts_list.add_widget(
                TwoLineIconListItem(text=rtl("مجوز مشاهده کارکرد را ندارید."))
            )
            return
        try:
            with database.get_connection() as conn:
                rows = conn.execute("SELECT * FROM timesheets ORDER BY id DESC LIMIT 50").fetchall()
                if not view_all:
                    rows = [r for r in rows if r["username"] == username]
                if not rows:
                    self.ts_list.add_widget(TwoLineIconListItem(text=rtl("کارکردی ثبت نشده است.")))
                for r in rows:
                    st = "تاییدشده" if r["status"] == "approved" else ("ردشده" if r["status"] == "rejected" else "در انتظار")
                    item = TwoLineIconListItem(
                        text=rtl(f"{r['username']} — {r['hours']} ساعت کار"),
                        secondary_text=rtl(f"تاریخ: {r['work_date']} | وضعیت: {st} | {r.get('description') or ''}"),
                    )
                    item.add_widget(IconLeftWidget(icon="clock-check-outline"))
                    self.ts_list.add_widget(item)
        except Exception as exc:
            self._show_error(exc)

    def _dialog_new_timesheet(self, *_args):
        if not self._require_permission("timesheets.create"):
            return
        hours_f = MDTextField(text="8.0", hint_text=rtl("ساعات کار"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        desc_f = MDTextField(hint_text=rtl("توضیحات فعال‌سازی"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        project_row, project = self._project_selector()
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="180dp")
        content.add_widget(project_row)
        content.add_widget(hours_f)
        content.add_widget(desc_f)

        holder = {}
        def save(*_a):
            try:
                h = float(hours_f.text or 0)
                if (
                    project["id"] is None
                    or not math.isfinite(h)
                    or not 0 < h <= 24
                ):
                    raise ValueError("پروژه و ساعات معتبر (بیشتر از صفر و حداکثر ۲۴) الزامی است.")
                uname = self.current_user.get("username", "user")
                database.create_timesheet(
                    uname,
                    hours=h,
                    description=desc_f.text.strip(),
                    project_id=project["id"],
                )
                self._refresh_timesheets()
                holder["d"].dismiss()
            except Exception as exc:
                self._show_error(exc)

        dialog = MDDialog(
            title=rtl("ثبت کارکرد دستی"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("ثبت"), font_name="Vazirmatn", md_bg_color=self.colors.get("accent"), on_release=save),
            ]
        )
        holder["d"] = dialog
        dialog.open()

    # ------------------------------------------------------------------
    # 6) درخواست مصالح
    # ------------------------------------------------------------------
    def _build_requests_tab(self):
        tab = TabItem(title=rtl("درخواست مصالح"))
        box = MDBoxLayout(orientation="vertical", spacing="8dp", padding="12dp")

        self.btn_new_request = MDRaisedButton(text=rtl("+ ثبت درخواست مصالح"), font_name="Vazirmatn", size_hint=(1, None), height="44dp", md_bg_color=self.colors.get("accent"), on_release=self._dialog_new_request)
        box.add_widget(self.btn_new_request)

        scroll = ScrollView(bar_width="0dp")
        self.req_list = MDList()
        scroll.add_widget(self.req_list)
        box.add_widget(scroll)

        tab.add_widget(box)
        self.tabs.add_widget(tab)

    def _refresh_requests(self):
        self.req_list.clear_widgets()
        username = self.current_user.get("username", "")
        view_all = self._allowed("requests.view")
        if not view_all and not self._allowed("requests.create"):
            self.req_list.add_widget(
                TwoLineIconListItem(text=rtl("مجوز مشاهده درخواست‌ها را ندارید."))
            )
            return
        try:
            with database.get_connection() as conn:
                rows = conn.execute("SELECT * FROM material_requests ORDER BY id DESC LIMIT 50").fetchall()
                if not view_all:
                    rows = [r for r in rows if r["requester"] == username]
                if not rows:
                    self.req_list.add_widget(TwoLineIconListItem(text=rtl("درخواست مصالحی وجود ندارد.")))
                for r in rows:
                    st = "تاییدشده" if r["status"] == "approved" else ("ردشده" if r["status"] == "rejected" else "در انتظار تایید")
                    item = TwoLineIconListItem(
                        text=rtl(f"{r['title']} (درخواست‌کننده: {r['requester']})"),
                        secondary_text=rtl(f"برآورد: {r['total_estimate']:,.0f} | وضعیت: {st}"),
                    )
                    item.add_widget(IconLeftWidget(icon="clipboard-text-outline"))
                    self.req_list.add_widget(item)
        except Exception as exc:
            self._show_error(exc)

    def _dialog_new_request(self, *_args):
        if not self._require_permission("requests.create"):
            return
        title_f = MDTextField(hint_text=rtl("عنوان درخواست یا عنوان تجهیزات"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        desc_f = MDTextField(hint_text=rtl("جزئیات مصالح مورد نیاز"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        est_f = MDTextField(text="0", hint_text=rtl("برآورد هزینه (تومان)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")

        project_row, project = self._project_selector()
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="250dp")
        content.add_widget(project_row)
        content.add_widget(title_f)
        content.add_widget(desc_f)
        content.add_widget(est_f)

        holder = {}
        def save(*_a):
            try:
                t = title_f.text.strip()
                estimate = float(est_f.text or 0)
                if (
                    not t
                    or project["id"] is None
                    or not math.isfinite(estimate)
                    or estimate < 0
                ):
                    raise ValueError("پروژه، عنوان و برآورد معتبر الزامی است.")
                uname = self.current_user.get("username", "user")
                database.create_material_request(
                    uname,
                    t,
                    desc_f.text.strip(),
                    project_id=project["id"],
                    total_estimate=estimate,
                )
                self._refresh_requests()
                holder["d"].dismiss()
            except Exception as exc:
                self._show_error(exc)

        dialog = MDDialog(
            title=rtl("ثبت درخواست مصالح"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("ثبت"), font_name="Vazirmatn", md_bg_color=self.colors.get("accent"), on_release=save),
            ]
        )
        holder["d"] = dialog
        dialog.open()

    # ------------------------------------------------------------------
    # 7) هزینه‌ها
    # ------------------------------------------------------------------
    def _build_expenses_tab(self):
        tab = TabItem(title=rtl("هزینه‌ها"))
        box = MDBoxLayout(orientation="vertical", spacing="8dp", padding="12dp")

        self.btn_new_expense = MDRaisedButton(text=rtl("+ ثبت هزینه جدید"), font_name="Vazirmatn", size_hint=(1, None), height="44dp", md_bg_color=self.colors.get("accent"), on_release=self._dialog_new_expense)
        box.add_widget(self.btn_new_expense)

        scroll = ScrollView(bar_width="0dp")
        self.exp_list = MDList()
        scroll.add_widget(self.exp_list)
        box.add_widget(scroll)

        tab.add_widget(box)
        self.tabs.add_widget(tab)

    def _refresh_expenses(self):
        self.exp_list.clear_widgets()
        username = self.current_user.get("username", "")
        view_all = self._allowed("finance.reports_view")
        if not view_all and not self._allowed("finance.expense.create"):
            self.exp_list.add_widget(
                TwoLineIconListItem(text=rtl("مجوز مشاهده هزینه‌ها را ندارید."))
            )
            return
        try:
            with database.get_connection() as conn:
                rows = conn.execute("SELECT * FROM expenses ORDER BY id DESC LIMIT 50").fetchall()
                if not view_all:
                    rows = [r for r in rows if r["created_by"] == username]
                if not rows:
                    self.exp_list.add_widget(TwoLineIconListItem(text=rtl("هزینه‌ای ثبت نشده است.")))
                for r in rows:
                    st = "تاییدشده" if r["status"] == "approved" else ("ردشده" if r["status"] == "rejected" else "در انتظار")
                    item = TwoLineIconListItem(
                        text=rtl(f"{r['title']} — {r['amount']:,.0f} تومان"),
                        secondary_text=rtl(f"ثبت‌کننده: {r['created_by']} | وضعیت: {st}"),
                    )
                    item.add_widget(IconLeftWidget(icon="cash-minus"))
                    self.exp_list.add_widget(item)
        except Exception as exc:
            self._show_error(exc)

    def _dialog_new_expense(self, *_args):
        if not self._require_permission("finance.expense.create"):
            return
        title_f = MDTextField(hint_text=rtl("عنوان هزینه (مثلاً: خرید کابل)"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")
        amount_f = MDTextField(hint_text=rtl("مبلغ (تومان)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        cat_f = MDTextField(text="تجهیزات", hint_text=rtl("دسته‌بندی"), mode="rectangle", font_name="Vazirmatn", size_hint_y=None, height="54dp")

        project_row, project = self._project_selector()
        content = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="250dp")
        content.add_widget(project_row)
        content.add_widget(title_f)
        content.add_widget(amount_f)
        content.add_widget(cat_f)

        holder = {}
        def save(*_a):
            try:
                t = title_f.text.strip()
                a = float(amount_f.text or 0)
                if not t or project["id"] is None or not math.isfinite(a) or a <= 0:
                    raise ValueError("پروژه، عنوان و مبلغ معتبر (بیشتر از صفر) الزامی است.")
                uname = self.current_user.get("username", "user")
                database.create_expense(
                    t,
                    a,
                    cat_f.text.strip(),
                    created_by=uname,
                    project_id=project["id"],
                )
                self._refresh_expenses()
                holder["d"].dismiss()
            except Exception as exc:
                self._show_error(exc)

        dialog = MDDialog(
            title=rtl("ثبت هزینه کارگاه"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text=rtl("انصراف"), font_name="Vazirmatn", on_release=lambda *_: holder["d"].dismiss()),
                MDRaisedButton(text=rtl("ثبت"), font_name="Vazirmatn", md_bg_color=self.colors.get("accent"), on_release=save),
            ]
        )
        holder["d"] = dialog
        dialog.open()

    # ------------------------------------------------------------------
    # 8) پیام‌ها
    # ------------------------------------------------------------------
    def _build_messages_tab(self):
        tab = TabItem(title=rtl("پیام‌ها"))
        scroll = ScrollView(bar_width="0dp")
        self.msg_list = MDList()
        scroll.add_widget(self.msg_list)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _refresh_messages(self):
        self.msg_list.clear_widgets()
        if not self._allowed("messages.view"):
            self.msg_list.add_widget(
                TwoLineIconListItem(text=rtl("مجوز مشاهده پیام‌ها را ندارید."))
            )
            return
        try:
            uname = self.current_user.get("username", "")
            with database.get_connection() as conn:
                rows = conn.execute("SELECT * FROM messages WHERE receiver = ? OR sender = ? ORDER BY id DESC LIMIT 30", (uname, uname)).fetchall()
                if not rows:
                    self.msg_list.add_widget(TwoLineIconListItem(text=rtl("پیامی وجود ندارد.")))
                for r in rows:
                    item = TwoLineIconListItem(
                        text=rtl(f"از {r['sender']}: {r['subject'] or 'بدون عنوان'}"),
                        secondary_text=rtl(r['body'][:40] if r['body'] else ""),
                    )
                    item.add_widget(IconLeftWidget(icon="email-outline"))
                    self.msg_list.add_widget(item)
        except Exception as exc:
            self._show_error(exc)

    # ------------------------------------------------------------------
    # 9) مرکز تاییدات
    # ------------------------------------------------------------------
    def _build_approvals_tab(self):
        tab = TabItem(title=rtl("مرکز تاییدات"))
        scroll = ScrollView(bar_width="0dp")
        self.appr_list = MDList()
        scroll.add_widget(self.appr_list)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _refresh_approvals(self):
        self.appr_list.clear_widgets()
        can_manage = self._allowed("approvals.manage")
        can_report = can_manage or self._allowed("reports.approve")
        can_timesheet = can_manage or self._allowed("timesheets.approve")
        can_material = can_manage or self._allowed("requests.approve")
        can_expense = can_manage or self._allowed("finance.expense.edit")
        can_view = (
            self._allowed("approvals.view")
            or can_report
            or can_timesheet
            or can_material
            or can_expense
        )
        if not can_view:
            self.appr_list.add_widget(
                TwoLineIconListItem(text=rtl("مجوز مشاهده تأییدها را ندارید."))
            )
            return
        try:
            with database.get_connection() as conn:
                reports = (
                    conn.execute(
                        "SELECT id, title, author FROM reports WHERE status = 'pending'"
                    ).fetchall()
                    if can_report or self._allowed("approvals.view")
                    else []
                )
                timesheets = (
                    conn.execute(
                        "SELECT id, username, work_date, hours FROM timesheets "
                        "WHERE status = 'pending'"
                    ).fetchall()
                    if can_timesheet or self._allowed("approvals.view")
                    else []
                )
                mats = (
                    conn.execute(
                        "SELECT id, title, requester FROM material_requests "
                        "WHERE status = 'pending'"
                    ).fetchall()
                    if can_material or self._allowed("approvals.view")
                    else []
                )
                exps = (
                    conn.execute(
                        "SELECT id, title, amount, created_by FROM expenses "
                        "WHERE status = 'pending'"
                    ).fetchall()
                    if can_expense or self._allowed("approvals.view")
                    else []
                )

                total_pending = (
                    len(reports) + len(timesheets) + len(mats) + len(exps)
                )
                if total_pending == 0:
                    self.appr_list.add_widget(TwoLineIconListItem(text=rtl("هیچ موردی در انتظار تایید وجود ندارد.")))

                for r in reports:
                    rid = r["id"]
                    item = TwoLineIconListItem(
                        text=rtl(f"گزارش: {r['title']} ({r['author']})"),
                        secondary_text=rtl(
                            "لمس برای تأیید"
                            if can_report
                            else "فقط مشاهده"
                        ),
                    )
                    if can_report:
                        item.bind(
                            on_release=lambda _w, id_=rid: self._quick_approve_report(id_)
                        )
                    item.add_widget(IconLeftWidget(icon="file-document-outline"))
                    self.appr_list.add_widget(item)

                for t in timesheets:
                    tid = t["id"]
                    item = TwoLineIconListItem(
                        text=rtl(f"کارکرد: {t['username']} — {t['hours']} ساعت"),
                        secondary_text=rtl(
                            f"تاریخ: {t['work_date']} — "
                            + ("لمس برای تأیید" if can_timesheet else "فقط مشاهده")
                        ),
                    )
                    if can_timesheet:
                        item.bind(
                            on_release=lambda _w, id_=tid: self._quick_approve_timesheet(id_)
                        )
                    item.add_widget(IconLeftWidget(icon="clock-check-outline"))
                    self.appr_list.add_widget(item)

                for m in mats:
                    mid = m["id"]
                    item = TwoLineIconListItem(
                        text=rtl(f"درخواست مصالح: {m['title']} ({m['requester']})"),
                        secondary_text=rtl(
                            "لمس برای تأیید"
                            if can_material
                            else "فقط مشاهده"
                        ),
                    )
                    if can_material:
                        item.bind(
                            on_release=lambda _w, id_=mid: self._quick_approve_material(id_)
                        )
                    item.add_widget(IconLeftWidget(icon="package-variant-closed"))
                    self.appr_list.add_widget(item)

                for e in exps:
                    eid = e["id"]
                    item = TwoLineIconListItem(
                        text=rtl(f"هزینه: {e['title']} ({e['amount']:,.0f} تومان)"),
                        secondary_text=rtl(
                            f"ثبت‌کننده: {e['created_by']} — "
                            + ("لمس برای تأیید" if can_expense else "فقط مشاهده")
                        ),
                    )
                    if can_expense:
                        item.bind(
                            on_release=lambda _w, id_=eid: self._quick_approve_expense(id_)
                        )
                    item.add_widget(IconLeftWidget(icon="cash-minus"))
                    self.appr_list.add_widget(item)
        except Exception as exc:
            self._show_error(exc)

    def _quick_approve_report(self, report_id):
        if not (
            self._allowed("approvals.manage")
            or self._allowed("reports.approve")
        ):
            self._show_error("مجوز تأیید گزارش را ندارید.")
            return
        try:
            database.update_report_status(report_id, "approved", self.current_user.get("username", "admin"))
            self.refresh()
        except Exception as exc:
            self._show_error(exc)

    def _quick_approve_material(self, request_id):
        if not (
            self._allowed("approvals.manage")
            or self._allowed("requests.approve")
        ):
            self._show_error("مجوز تأیید درخواست مصالح را ندارید.")
            return
        try:
            with database.get_connection() as conn:
                cursor = conn.execute(
                    "UPDATE material_requests SET status = 'approved', "
                    "approved_by = ?, approved_at = ? "
                    "WHERE id = ? AND status = 'pending'",
                    (
                        self.current_user.get("username", "admin"),
                        database._now(),
                        request_id,
                    ),
                )
                conn.commit()
                if cursor.rowcount != 1:
                    raise ValueError("درخواست در انتظار وجود ندارد یا قبلاً بررسی شده است.")
            self.refresh()
        except Exception as exc:
            self._show_error(exc)

    def _quick_approve_timesheet(self, timesheet_id):
        if not (
            self._allowed("approvals.manage")
            or self._allowed("timesheets.approve")
        ):
            self._show_error("مجوز تأیید کارکرد را ندارید.")
            return
        try:
            with database.get_connection() as conn:
                cursor = conn.execute(
                    "UPDATE timesheets SET status = 'approved', approved_by = ?, "
                    "updated_at = ? WHERE id = ? AND status = 'pending'",
                    (
                        self.current_user.get("username", "admin"),
                        database._now(),
                        timesheet_id,
                    ),
                )
                conn.commit()
                if cursor.rowcount != 1:
                    raise ValueError("کارکرد در انتظار وجود ندارد یا قبلاً بررسی شده است.")
            self.refresh()
        except Exception as exc:
            self._show_error(exc)

    def _quick_approve_expense(self, expense_id):
        if not (
            self._allowed("approvals.manage")
            or self._allowed("finance.expense.edit")
        ):
            self._show_error("مجوز تأیید هزینه را ندارید.")
            return
        try:
            with database.get_connection() as conn:
                cursor = conn.execute(
                    "UPDATE expenses SET status = 'approved', approved_by = ? "
                    "WHERE id = ? AND status = 'pending'",
                    (self.current_user.get("username", "admin"), expense_id),
                )
                conn.commit()
                if cursor.rowcount != 1:
                    raise ValueError("هزینه در انتظار وجود ندارد یا قبلاً بررسی شده است.")
            self.refresh()
        except Exception as exc:
            self._show_error(exc)

