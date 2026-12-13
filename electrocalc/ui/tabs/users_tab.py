"""پنل مدیریت کاربران، مجوزها، پلتفرم‌ها، نشست‌ها و فعالیت‌ها."""

import shutil
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import ttk, messagebox, filedialog

from electrocalc.auth import catalog
from electrocalc.auth import permissions as perms_module
from electrocalc.auth import security
from electrocalc.auth import sessions
from electrocalc.auth import users as users_module
from electrocalc.ui.font_system import fa, mono
from electrocalc.config import constants as C
from electrocalc.config.themes import active_palette
from electrocalc.ui.design_system import icon_button, apply_icon, fit_dialog, pill_button
from electrocalc.ui.premium_components import (
    PageHeader, family_of, harmonize_dialog,
)
from electrocalc.ui.scrollable_frame import ScrollableFrame
from electrocalc.ui.change_password_dialog import ChangePasswordDialog
from electrocalc.ui.permissions_dialog import PermissionsDialog
from electrocalc.ui.user_sessions_dialog import ActivityDialog, SessionsDialog
from electrocalc.ui.zoom import photo_image
from electrocalc.utils.avatar import get_avatar
from electrocalc.utils.paths import media_dir


_STATUS_LABELS = catalog.ACCOUNT_STATUS_LABELS
_ROLE_FA = {"admin": "مدیر", "engineer": "مهندس", "viewer": "ناظر"}
_ROLE_FA_REV = {v: k for k, v in _ROLE_FA.items()}
_STATUS_FA_REV = {v: k for k, v in _STATUS_LABELS.items()}

# مجوزهای عمومی اولیه برای حساب جدید؛ هیچ دسترسی شغلی از نقش استنتاج نمی‌شود.
_BASE_NEW_USER_PERMISSIONS = [
    "app.login", "home.view", "dashboard.view", "notifications.view",
    "global_search.use", "profile.view", "profile.edit", "settings.personal",
]


def _fmt_time(value):
    if not value:
        return "—"
    return str(value)[:16].replace("T", " ")


def _role_text(user):
    if perms_module.is_superadmin(user):
        return "مدیر اصلی"
    return _ROLE_FA.get(user["role"], user["role"] or "—")


def _platform_text(user):
    return "ویندوز" if int(user["platform_windows"] or 0) else "—"


class UsersTab(ScrollableFrame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=20)
        self.app = app
        self.palette = getattr(app, "palette", None) or active_palette()
        self.family = family_of(self.palette)
        self._search_job = None
        self._stat_vars = {}
        self._rows_by_username = {}
        self._build_filters()
        self.build_ui()
        self.refresh()

    # ------------------------------------------------------------------
    # رابط
    # ------------------------------------------------------------------
    def _build_filters(self):
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._schedule_refresh())
        self.status_var = tk.StringVar(value="همه (بدون بایگانی)")

    def build_ui(self):
        parent = self.inner
        p = self.palette

        header = PageHeader(parent, p, title="مدیریت کاربران",
                            subtitle="حساب‌ها، مجوزهای اختصاصی، پلتفرم‌ها و نشست‌ها",
                            eyebrow="دسترسی و امنیت")
        header.pack(fill="x", pady=(0, 14))

        # نوار اصلی — آیکون‌ها، متن‌ها، ترتیب و عملکردها بدون تغییر.
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill="x", pady=(0, 10))
        icon_button(btn_frame, "add_user", self._new_user).pack(side="left")
        icon_button(btn_frame, "refresh", self.refresh).pack(side="left", padx=8)
        icon_button(btn_frame, "edit",
                    self._edit_permissions).pack(side="left")
        icon_button(btn_frame, "clock",
                    self._toggle_timer, text="تایمر").pack(side="left", padx=8)
        icon_button(btn_frame, "permissions",
                    self._change_password).pack(side="left")
        icon_button(btn_frame, "approve",
                    self._toggle_active, text="فعال").pack(side="left", padx=8)
        icon_button(btn_frame, "delete",
                    self._delete_user).pack(side="left")

        # ابزارهای مدیریتی تکمیلی
        secondary = tk.Frame(parent, bg=p["bg"])
        secondary.pack(fill="x", pady=(0, 10))
        ttk.Button(secondary, text="ویرایش حساب",
                   command=self._edit_user).pack(side="right", padx=3)
        ttk.Button(secondary, text="تغییر وضعیت",
                   command=self._change_status).pack(side="right", padx=3)
        ttk.Button(secondary, text="نشست‌ها و دستگاه‌ها",
                   command=self._open_sessions).pack(side="right", padx=3)
        ttk.Button(secondary, text="📤 خروجی حساب",
                   command=self._export_account).pack(side="right", padx=3)
        ttk.Button(secondary, text="دستگاه‌های ECACC",
                   command=self._open_ecacc_devices).pack(side="right", padx=3)
        ttk.Button(secondary, text="فعالیت کاربر",
                   command=self._open_activity).pack(side="right", padx=3)
        ttk.Button(secondary, text="ویرایش مجوزها",
                   command=self._edit_permissions).pack(side="right", padx=3)

        # فیلترها
        filters = tk.Frame(
            parent, bg=p["card"], highlightbackground=p["border"],
            highlightthickness=1, padx=10, pady=8)
        filters.pack(fill="x", pady=(0, 10))

        search_box = tk.Frame(filters, bg=p["card"])
        search_box.pack(side="right", fill="x", expand=True)
        tk.Label(search_box, text="جست‌وجو", bg=p["card"], fg=p["muted"],
                 font=fa(8, "semibold")).pack(anchor="e")
        ttk.Entry(search_box, textvariable=self.search_var).pack(
            fill="x", pady=(2, 0))

        status_box = tk.Frame(filters, bg=p["card"])
        status_box.pack(side="right", padx=10)
        tk.Label(status_box, text="وضعیت", bg=p["card"], fg=p["muted"],
                 font=fa(8, "semibold")).pack(anchor="e")
        self.status_combo = ttk.Combobox(
            status_box, textvariable=self.status_var, state="readonly",
            width=18,
            values=["همه (بدون بایگانی)", "همه (همراه بایگانی)",
                    "فعال", "غیرفعال", "مسدود", "بایگانی", "حذف شده"])
        self.status_combo.pack(pady=(2, 0))
        self.status_combo.bind("<<ComboboxSelected>>",
                               lambda e: self.refresh())

        ttk.Button(filters, text="پاک‌کردن فیلتر",
                   command=self._reset_filters).pack(side="left", padx=4)

        # کارت‌های خلاصه
        stats = tk.Frame(parent, bg=p["bg"])
        stats.pack(fill="x", pady=(0, 10))
        for index, (key, label, color) in enumerate((
            ("total", "کل حساب‌ها", p["accent"]),
            ("active", "فعال", p["success"]),
            ("restricted", "غیرفعال / مسدود / بایگانی", p["danger"]),
            ("sessions", "نشست‌های فعال", p["muted"]),
        )):
            card = tk.Frame(
                stats, bg=p["card"], highlightbackground=p["border"],
                highlightthickness=1, padx=12, pady=8)
            card.grid(row=0, column=index, sticky="nsew", padx=(0 if index == 0 else 6, 0))
            stats.columnconfigure(index, weight=1)
            value_var = tk.StringVar(value="۰")
            self._stat_vars[key] = value_var
            tk.Label(card, textvariable=value_var, bg=p["card"],
                     fg=color, anchor="e",
                     font=fa(16, "bold")).pack(fill="x")
            tk.Label(card, text=label, bg=p["card"], fg=p["muted"],
                     anchor="e", font=fa(8, "regular")).pack(fill="x")

        # جدول
        table_frame = tk.Frame(parent, bg=p["bg"])
        table_frame.pack(fill="both", expand=True)
        cols = ("id", "username", "full_name", "role", "status",
                "platforms", "sessions", "last_login", "timer")
        self.tree = ttk.Treeview(table_frame, columns=cols, show="headings",
                                 height=14)
        headings = {
            "id": ("ID", 45),
            "username": ("نام کاربری", 115),
            "full_name": ("نام کامل", 150),
            "role": ("نقش نمایشی", 95),
            "status": ("وضعیت", 90),
            "platforms": ("پلتفرم‌ها", 115),
            "sessions": ("نشست فعال", 75),
            "last_login": ("آخرین ورود", 125),
            "timer": ("تایمر", 70),
        }
        for key in cols:
            text, width = headings[key]
            self.tree.heading(key, text=text)
            self.tree.column(key, width=width, anchor="center")

        p = self.palette
        self.tree.tag_configure("blocked", foreground=p["danger"])
        self.tree.tag_configure("disabled", foreground=p.get("warning", p["muted"]))
        self.tree.tag_configure("archived", foreground=p["muted"])
        self.tree.tag_configure("deleted", foreground=p["danger"])
        self.tree.tag_configure("active", foreground=p["text"])

        vsb = ttk.Scrollbar(table_frame, orient="vertical",
                            command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")
        self.tree.pack(side="right", fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self._edit_user())
        self.tree.bind("<Return>", lambda e: self._edit_user())
        self.tree.bind("<Button-3>", self._show_context_menu)

        self.context_menu = tk.Menu(self.tree, tearoff=0)
        self.context_menu.add_command(label="ویرایش حساب",
                                      command=self._edit_user)
        self.context_menu.add_command(label="ویرایش مجوزها",
                                      command=self._edit_permissions)
        self.context_menu.add_command(label="تغییر وضعیت",
                                      command=self._change_status)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="نشست‌ها و دستگاه‌ها",
                                      command=self._open_sessions)
        self.context_menu.add_command(label="فعالیت کاربر",
                                      command=self._open_activity)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="تغییر رمز",
                                      command=self._change_password)
        self.context_menu.add_command(label="بایگانی حساب",
                                      command=self._delete_user)

    # ------------------------------------------------------------------
    # داده
    # ------------------------------------------------------------------
    def _schedule_refresh(self):
        if self._search_job:
            try:
                self.after_cancel(self._search_job)
            except Exception:
                pass
        self._search_job = self.after(300, self.refresh)

    def _reset_filters(self):
        self.search_var.set("")
        self.status_var.set("همه (بدون بایگانی)")
        self.refresh()

    def _current_filters(self):
        status_map = {
            "همه (بدون بایگانی)": (None, False),
            "همه (همراه بایگانی)": (None, True),
            "فعال": ("active", False),
            "غیرفعال": ("disabled", False),
            "مسدود": ("blocked", False),
            "بایگانی": ("archived", False),
            "حذف شده": ("deleted", False),
        }
        status, include_archived = status_map.get(
            self.status_var.get(), (None, False))
        return (self.search_var.get() or "").strip(), status, include_archived

    def refresh(self):
        self._search_job = None
        selection = self.tree.selection()
        selected_username = None
        if selection:
            selected_username = self._rows_by_username.get(
                selection[0], {}).get("username")

        search, status, include_archived = self._current_filters()
        try:
            if search or status or include_archived:
                rows = users_module.list_users(
                    search=search, status=status,
                    include_archived=include_archived)
            else:
                rows = users_module.list_users(include_archived=False)
        except PermissionError as exc:
            messagebox.showerror("عدم دسترسی", str(exc),
                                 parent=self.winfo_toplevel())
            rows = []
        except Exception as exc:
            messagebox.showerror("خطا", str(exc),
                                 parent=self.winfo_toplevel())
            rows = []

        for item in self.tree.get_children():
            self.tree.delete(item)
        self._rows_by_username = {}
        status_counts = {"active": 0, "restricted": 0, "sessions": 0}
        for row in rows:
            username = row["username"]
            self._rows_by_username[str(row["id"])] = dict(row)
            status_key = row["account_status"] or (
                "active" if row["active"] else "disabled")
            timer = "دارد" if perms_module.has_permission(row, "timer.use") \
                else "ندارد"
            active_sessions = int(row["active_sessions"] or 0) \
                if "active_sessions" in row.keys() else 0
            if status_key == "active":
                status_counts["active"] += 1
            else:
                status_counts["restricted"] += 1
            status_counts["sessions"] += active_sessions
            self.tree.insert("", "end", iid=str(row["id"]), tags=(status_key,),
                             values=(
                row["id"], username, row["full_name"] or "—",
                _role_text(row),
                _STATUS_LABELS.get(status_key, status_key),
                _platform_text(row), active_sessions,
                _fmt_time(row["last_login"]) if "last_login" in row.keys()
                else "—",
                timer,
            ))
            if selected_username == username:
                self.tree.selection_set(str(row["id"]))

        self._update_stats(len(rows), status_counts)

    def _update_stats(self, total, counts):
        try:
            all_rows = users_module.list_users(include_archived=True)
            active = sum(
                1 for row in all_rows
                if (row["account_status"] or "") == "active"
            )
            sessions_count = sum(
                int(row["active_sessions"] or 0)
                for row in all_rows if "active_sessions" in row.keys()
            )
            total = len(all_rows)
            restricted = sum(
                1 for row in all_rows
                if (row["account_status"] or "") != "active"
            )
        except Exception:
            active = counts["active"]
            restricted = counts["restricted"]
            sessions_count = counts["sessions"]

        self._stat_vars["total"].set(f"{total:,}")
        self._stat_vars["active"].set(f"{active:,}")
        self._stat_vars["restricted"].set(f"{restricted:,}")
        self._stat_vars["sessions"].set(f"{sessions_count:,}")

    def _selected_user(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("انتخاب کاربر",
                                   "اول یک کاربر را از جدول انتخاب کنید.",
                                   parent=self.winfo_toplevel())
            return None
        row = self._rows_by_username.get(selection[0])
        if not row:
            return None
        fresh = users_module.get_user(row["username"])
        return fresh or row

    def _selected_username(self):
        user = self._selected_user()
        return user["username"] if user else None

    def _export_account(self):
        username = self._selected_username()
        if not username:
            return
        try:
            security.require("users.view")
        except PermissionError:
            messagebox.showerror("دسترسی", "مجوز لازم را ندارید.",
                                 parent=self.winfo_toplevel())
            return
        from tkinter import filedialog, simpledialog
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="خروجی حساب کاربری",
            defaultextension=".ecacc",
            filetypes=[("فایل حساب ElectroCalc", "*.ecacc"),
                       ("همه فایل‌ها", "*.*")],
            initialfile=f"account_{username}.ecacc",
        )
        if not path:
            return
        opts = self._ask_export_options()
        if opts is None:
            return
        account_mode, target_device_id, expires_at = opts
        passphrase = simpledialog.askstring(
            "گذرواژه فایل",
            "یک گذرواژه برای رمزنگاری فایل حساب انتخاب کنید\n"
            "(حداقل ۶ کاراکتر — این گذرواژه را به کاربر می‌دهید):",
            show="*", parent=self.winfo_toplevel())
        if not passphrase:
            return
        confirm = simpledialog.askstring(
            "تأیید گذرواژه",
            "گذرواژه را دوباره وارد کنید:",
            show="*", parent=self.winfo_toplevel())
        if confirm != passphrase:
            messagebox.showerror("خطا", "گذرواژه‌ها یکسان نیستند.",
                                 parent=self.winfo_toplevel())
            return
        issuer_pass = simpledialog.askstring(
            "کلید صادرکننده",
            "گذرواژه کلید خصوصی صادرکننده را وارد کنید\n"
            "(برای امضای فایل حساب لازم است):",
            show="*", parent=self.winfo_toplevel())
        if not issuer_pass:
            return
        try:
            from electrocalc.core import account_transfer
            account_transfer.export_account(
                username, passphrase, path,
                target_device_id=target_device_id,
                account_mode=account_mode,
                expires_at=expires_at,
                issuer_username=(self._actor() or {}).get(
                    "username", "admin"),
                issuer_passphrase=issuer_pass)
        except Exception as exc:
            messagebox.showerror("خروجی حساب", str(exc),
                                 parent=self.winfo_toplevel())
            return
        mode_fa = {"standard": "عادی", "device": "مقید به دستگاه",
                   "org": "سازمانی"}[account_mode]
        extra = (f"\n\nحالت حساب: {mode_fa}"
                 + (f"\nدستگاه مقصد: {target_device_id}"
                    if target_device_id else ""))
        messagebox.showinfo(
            "خروجی حساب",
            f"فایل حساب «{username}» ساخته شد:\n{path}{extra}\n\n"
            "این فایل را از راه دور (تلگرام، ایمیل و…) برای کاربر بفرستید "
            "و گذرواژه فایل را جداگانه به او اطلاع دهید.",
            parent=self.winfo_toplevel())

    def _ask_export_options(self):
        """دیالوگ انتخاب حالت حساب، Device ID مقصد و انقضای اختیاری."""
        from tkinter import simpledialog  # noqa: F401
        win = tk.Toplevel(self.winfo_toplevel())
        win.title("گزینه‌های فایل حساب")
        win.transient(self.winfo_toplevel())
        win.grab_set()
        p = self.palette if hasattr(self, "palette") else {}
        bg = p.get("bg", "#F4F6FB") if isinstance(p, dict) else "#F4F6FB"
        result = {"mode": "device", "device": "", "expires": ""}

        tk.Label(win, text="حالت حساب:", bg=bg).grid(
            row=0, column=0, sticky="e", padx=10, pady=8)
        mode_var = tk.StringVar(value="مقید به دستگاه")
        mode_box = ttk.Combobox(
            win, textvariable=mode_var, state="readonly", width=22,
            values=["عادی (بدون قفل دستگاه)", "مقید به دستگاه",
                    "سازمانی (مدیریت دستگاه)"])
        mode_box.grid(row=0, column=1, padx=10, pady=8)

        tk.Label(win, text="Device ID مقصد:\n(EC-… از کاربر بگیرید)",
                 bg=bg, justify="right").grid(
            row=1, column=0, sticky="e", padx=10, pady=8)
        device_var = tk.StringVar()
        ttk.Entry(win, textvariable=device_var, width=30).grid(
            row=1, column=1, padx=10, pady=8)

        tk.Label(win, text="تاریخ انقضا (اختیاری):\nYYYY-MM-DD", bg=bg,
                 justify="right").grid(
            row=2, column=0, sticky="e", padx=10, pady=8)
        expires_var = tk.StringVar()
        ttk.Entry(win, textvariable=expires_var, width=30).grid(
            row=2, column=1, padx=10, pady=8)

        def _ok():
            mode_fa = mode_var.get()
            result["mode"] = ("standard" if mode_fa.startswith("عادی")
                              else "org" if mode_fa.startswith("سازمانی")
                              else "device")
            result["device"] = device_var.get().strip()
            result["expires"] = expires_var.get().strip()
            win.destroy()

        def _cancel():
            win.destroy()
            result["mode"] = None

        btns = tk.Frame(win, bg=bg)
        btns.grid(row=3, column=0, columnspan=2, pady=12)
        ttk.Button(btns, text="ساخت فایل", command=_ok).pack(
            side="right", padx=6)
        ttk.Button(btns, text="انصراف", command=_cancel).pack(
            side="right", padx=6)
        win.protocol("WM_DELETE_WINDOW", _cancel)
        self.winfo_toplevel().wait_window(win)
        if result["mode"] is None:
            return None
        if result["mode"] in ("device", "org") and not result["device"]:
            messagebox.showerror(
                "Device ID",
                "برای حساب مقید به دستگاه، Device ID مقصد الزامی است.",
                parent=self.winfo_toplevel())
            return None
        if result["expires"]:
            try:
                from datetime import datetime as _dt
                exp = _dt.fromisoformat(result["expires"])
                result["expires"] = exp.isoformat()
            except ValueError:
                messagebox.showerror(
                    "تاریخ انقضا", "فرمت تاریخ باید YYYY-MM-DD باشد.",
                    parent=self.winfo_toplevel())
                return None
        return result["mode"], result["device"] or None, \
            result["expires"] or None

    def _actor(self):
        return security.current_actor() or getattr(
            getattr(self, "app", None), "current_user", None)

    def _show_context_menu(self, event):
        row_id = self.tree.identify_row(event.y)
        if row_id:
            self.tree.selection_set(row_id)
            try:
                self.context_menu.tk_popup(event.x_root, event.y_root)
            finally:
                self.context_menu.grab_release()

    # ------------------------------------------------------------------
    # عملیات اصلی (همان دکمه‌ها)
    # ------------------------------------------------------------------
    def _new_user(self):
        try:
            security.require("users.create")
        except PermissionError as exc:
            messagebox.showerror("عدم دسترسی", str(exc),
                                 parent=self.winfo_toplevel())
            return
        NewUserDialog(self.winfo_toplevel(), on_done=self.refresh)

    def _edit_user(self):
        user = self._selected_user()
        if not user:
            return
        if perms_module.is_superadmin(user):
            messagebox.showinfo(
                "مدیر اصلی",
                "اطلاعات پروفایل مدیر اصلی از مسیر «ویرایش پروفایل» قابل تغییر است.",
                parent=self.winfo_toplevel())
            return
        try:
            security.require("users.edit")
        except PermissionError as exc:
            messagebox.showerror("عدم دسترسی", str(exc),
                                 parent=self.winfo_toplevel())
            return
        NewUserDialog(self.winfo_toplevel(), on_done=self.refresh,
                      user_row=user)

    def _edit_permissions(self):
        username = self._selected_username()
        if not username:
            return
        user_row = users_module.get_user(username)
        if not user_row:
            return
        dlg = PermissionsDialog(self.winfo_toplevel(), username, user_row,
                                on_done=self.refresh)
        self.wait_window(dlg.win)

    def _change_status(self):
        user = self._selected_user()
        if not user:
            return
        if perms_module.is_superadmin(user):
            messagebox.showerror("خطا", "وضعیت مدیر اصلی قابل تغییر نیست.",
                                 parent=self.winfo_toplevel())
            return
        try:
            security.require("users.disable")
        except PermissionError as exc:
            messagebox.showerror("عدم دسترسی", str(exc),
                                 parent=self.winfo_toplevel())
            return
        StatusDialog(self.winfo_toplevel(), user, on_done=self.refresh)

    def _open_sessions(self):
        username = self._selected_username()
        if not username:
            return
        try:
            security.require("users.sessions")
        except PermissionError as exc:
            messagebox.showerror("عدم دسترسی", str(exc),
                                 parent=self.winfo_toplevel())
            return
        dlg = SessionsDialog(self.winfo_toplevel(), username,
                             on_done=self.refresh)
        self.wait_window(dlg.win)

    def _open_activity(self):
        username = self._selected_username()
        if not username:
            return
        try:
            security.require_any(("users.activity", "audit.view"))
        except PermissionError as exc:
            messagebox.showerror("عدم دسترسی", str(exc),
                                 parent=self.winfo_toplevel())
            return
        dlg = ActivityDialog(self.winfo_toplevel(), username)
        self.wait_window(dlg.win)

    def _open_ecacc_devices(self):
        """فعال‌سازی‌های دستگاه ECACC و فایل‌های مصرف‌شده کاربر."""
        username = self._selected_username()
        if not username:
            return
        try:
            security.require("users.sessions")
        except PermissionError as exc:
            messagebox.showerror("عدم دسترسی", str(exc),
                                 parent=self.winfo_toplevel())
            return
        from electrocalc.core import account_transfer
        p = self.palette if hasattr(self, "palette") else active_palette()
        win = tk.Toplevel(self.winfo_toplevel())
        win.title(f"دستگاه‌های ECACC — {username}")
        win.transient(self.winfo_toplevel())
        win.grab_set()
        fit_dialog(win, 760, 480, self.winfo_toplevel())

        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=10, pady=10)

        act_frame = tk.Frame(nb)
        nb.add(act_frame, text="  فعال‌سازی‌ها  ")
        cols = ("device", "mode", "file", "status", "activated", "revoked")
        act_tree = ttk.Treeview(
            act_frame, columns=cols, show="headings", height=12)
        for c, h, w in [("device", "Device ID", 200), ("mode", "حالت", 80),
                        ("file", "فایل", 120), ("status", "وضعیت", 80),
                        ("activated", "فعال‌سازی", 140),
                        ("revoked", "لغو", 140)]:
            act_tree.heading(c, text=h)
            act_tree.column(c, width=w, anchor="center")
        act_tree.pack(fill="both", expand=True, padx=6, pady=6)
        self._ecacc_act_rows = {}

        cons_frame = tk.Frame(nb)
        nb.add(cons_frame, text="  فایل‌های مصرف‌شده  ")
        ccols = ("file", "device", "issuer", "mode", "consumed")
        cons_tree = ttk.Treeview(
            cons_frame, columns=ccols, show="headings", height=12)
        for c, h, w in [("file", "File ID", 220), ("device", "Device ID", 180),
                        ("issuer", "صادرکننده", 100), ("mode", "حالت", 80),
                        ("consumed", "زمان مصرف", 140)]:
            cons_tree.heading(c, text=h)
            cons_tree.column(c, width=w, anchor="center")
        cons_tree.pack(fill="both", expand=True, padx=6, pady=6)

        bar = tk.Frame(win)
        bar.pack(fill="x", padx=10, pady=(0, 10))

        def _refresh():
            for i in act_tree.get_children():
                act_tree.delete(i)
            self._ecacc_act_rows = {}
            mode_fa = {"device": "مقید", "org": "سازمانی", "standard": "عادی"}
            status_fa = {"active": "فعال", "revoked": "لغوشده"}
            for a in account_transfer.list_activations(username=username):
                iid = str(a["id"])
                self._ecacc_act_rows[iid] = a
                act_tree.insert("", "end", iid=iid, values=(
                    a["device_id"], mode_fa.get(a["account_mode"], "—"),
                    (a["file_id"] or "—")[:12],
                    status_fa.get(a["status"], a["status"]),
                    (a["activated_at"] or "")[:16].replace("T", " "),
                    (a["revoked_at"] or "—")[:16].replace("T", " "),
                ))
            for i in cons_tree.get_children():
                cons_tree.delete(i)
            for f in account_transfer.list_consumed_files(username=username):
                cons_tree.insert("", "end", values=(
                    (f["file_id"] or "—")[:16], f["device_id"],
                    f["issuer"] or "—",
                    {"device": "مقید", "org": "سازمانی"}.get(
                        f["account_mode"], "عادی"),
                    (f["consumed_at"] or "")[:16].replace("T", " "),
                ))

        def _revoke():
            sel = act_tree.selection()
            if not sel:
                messagebox.showwarning("انتخاب", "یک فعال‌سازی انتخاب کنید.",
                                       parent=win)
                return
            act = self._ecacc_act_rows.get(sel[0])
            if not act or act["status"] != "active":
                return
            actor = (security.current_actor() or {})
            if messagebox.askyesno(
                    "لغو فعال‌سازی",
                    f"فعال‌سازی دستگاه «{act['device_id']}» برای "
                    f"«{username}» لغو شود؟ ورود بعدی از این دستگاه "
                    "مسدود می‌شود.", parent=win):
                account_transfer.revoke_activation(
                    act["id"], revoked_by=actor.get("username", "admin"))
                self.refresh()
                _refresh()

        ttk.Button(bar, text="لغو فعال‌سازی انتخاب‌شده",
                   command=_revoke).pack(side="right", padx=4)
        ttk.Button(bar, text="بستن", command=win.destroy).pack(side="left")
        _refresh()

    def _toggle_timer(self):
        username = self._selected_username()
        if not username:
            return
        if username == "admin":
            messagebox.showerror("خطا", "admin همیشه بدون تایمر است.",
                                 parent=self.winfo_toplevel())
            return

        user = users_module.get_user(username)
        if not user:
            return

        actor = self._actor()
        current = perms_module.get_explicit_permissions(user)
        if "timer.use" in current:
            new_list = sorted(current - {"timer.use"})
            action = "غیرفعال"
        else:
            new_list = sorted(current | {"timer.use"})
            action = "فعال"

        try:
            if actor:
                perms_module.set_permissions_managed(actor, username, new_list)
            else:
                perms_module.set_permissions(username, new_list)
            messagebox.showinfo("موفق", f"تایمر برای «{username}» {action} شد.",
                                parent=self.winfo_toplevel())
            self.refresh()
        except Exception as e:
            messagebox.showerror("خطا", str(e),
                                 parent=self.winfo_toplevel())

    def _change_password(self):
        username = self._selected_username()
        if not username:
            return
        dlg = ChangePasswordDialog(self.winfo_toplevel(),
                                    target_username=username, need_old=False)
        self.wait_window(dlg.win)

    def _toggle_active(self):
        username = self._selected_username()
        if not username:
            return
        if username == "admin":
            messagebox.showerror("خطا", "کاربر admin را نمی‌توان غیرفعال کرد.",
                                 parent=self.winfo_toplevel())
            return
        try:
            new_state = users_module.toggle_active(username, actor=self._actor())
            msg = "کاربر فعال شد." if new_state else "کاربر غیرفعال شد."
            messagebox.showinfo("موفق", msg, parent=self.winfo_toplevel())
            self.refresh()
        except Exception as e:
            messagebox.showerror("خطا", str(e),
                                 parent=self.winfo_toplevel())

    def _delete_user(self):
        username = self._selected_username()
        if not username:
            return
        if username == "admin":
            messagebox.showerror("خطا", "کاربر admin را نمی‌توان حذف کرد.",
                                 parent=self.winfo_toplevel())
            return
        if not messagebox.askyesno(
                "حذف کاربر",
                f"کاربر «{username}» حذف شود؟\n\n"
                "سوابق، پروژه‌ها، گزارش‌ها و آمار این کاربر حفظ می‌شود "
                "و فقط دسترسی او برای همیشه قطع می‌گردد.\n"
                "(برای دیدن او فیلتر وضعیت را روی «همه (همراه بایگانی)» بگذارید.)",
                parent=self.winfo_toplevel()):
            return
        try:
            users_module.delete_user(self._actor(), username)
            messagebox.showinfo("موفق", "کاربر حذف شد و سوابق او حفظ شد.",
                                parent=self.winfo_toplevel())
            self.refresh()
        except Exception as e:
            messagebox.showerror("خطا", str(e),
                                 parent=self.winfo_toplevel())


# ======================================================================
# دیالوگ وضعیت حساب
# ======================================================================
class StatusDialog:
    def __init__(self, parent, user, on_done=None):
        self.user = user
        self.on_done = on_done
        self.palette = active_palette()
        self.family = family_of(self.palette)
        self.win = tk.Toplevel(parent)
        self.win.title(f"وضعیت حساب {user['username']}")
        self.win.transient(parent)
        self.win.grab_set()
        self._center(parent)
        self._build_ui()
        harmonize_dialog(self.win, self.palette, header=False)

    def _center(self, parent):
        fit_dialog(self.win, 420, 360, parent)

    def _build_ui(self):
        p = self.palette
        head = tk.Frame(self.win, bg=p["card"])
        head.pack(fill="x")
        tk.Frame(head, bg=p["accent"], height=4).pack(fill="x")
        tk.Label(head, text=f"تغییر وضعیت {self.user['username']}",
                 bg=p["card"], fg=p["text"], anchor="e",
                 font=fa(14, "bold")).pack(
            fill="x", padx=18, pady=12)

        self.status_var = tk.StringVar(
            value=self.user["account_status"] or "active")
        body = tk.Frame(self.win, bg=p["bg"])
        body.pack(fill="both", expand=True, padx=20, pady=12)
        descriptions = {
            "active": "کاربر می‌تواند وارد شود.",
            "disabled": "ورود موقتاً بسته می‌شود؛ اطلاعات حفظ می‌شود.",
            "blocked": "دسترسی مسدود و همه نشست‌ها لغو می‌شود.",
            "archived": "حساب بایگانی می‌شود؛ سوابق هرگز حذف نمی‌شود.",
            "deleted": "کاربر برای همیشه حذف می‌شود؛ سوابق و آمار حفظ می‌گردد.",
        }
        for key in catalog.ACCOUNT_STATUSES:
            frame = tk.Frame(body, bg=p["card"], padx=10, pady=7)
            frame.pack(fill="x", pady=3)
            ttk.Radiobutton(frame, text=_STATUS_LABELS.get(key, key),
                            value=key, variable=self.status_var).pack(anchor="e")
            tk.Label(frame, text=descriptions[key], bg=p["card"],
                     fg=p["muted"], anchor="e",
                     font=fa(8, "regular")).pack(fill="x")

        btns = tk.Frame(self.win, bg=p["bg"])
        btns.pack(fill="x", padx=20, pady=(0, 14))
        pill_button(btns, "ذخیره", command=self._save).pack(
            side="left", padx=4)
        pill_button(btns, "انصراف", command=self.win.destroy).pack(
            side="left", padx=4)

    def _save(self):
        actor = security.current_actor()
        try:
            users_module.set_account_status(
                actor, self.user["username"], self.status_var.get())
            if self.on_done:
                self.on_done()
            self.win.destroy()
        except Exception as exc:
            messagebox.showerror("خطا", str(exc), parent=self.win)


# ======================================================================
# دیالوگ ساخت/ویرایش حساب
# ======================================================================
class NewUserDialog:
    def __init__(self, parent, on_done=None, user_row=None):
        self.on_done = on_done
        self.user_row = dict(user_row) if user_row is not None else None
        self.is_edit = self.user_row is not None
        self.actor = security.current_actor()
        self.palette = active_palette()
        self.family = family_of(self.palette)
        self._avatar_photo = None
        self._avatar_changed = False
        self._avatar_cleared = False

        self.win = tk.Toplevel(parent)
        self.win.title("ویرایش حساب" if self.is_edit else "کاربر جدید")
        self.win.minsize(680, 560)
        self.win.transient(parent)
        self.win.grab_set()
        self._center(parent)
        self._build_ui()
        harmonize_dialog(self.win, self.palette, header=False)

    def _center(self, parent):
        self.win.update_idletasks()
        fit_dialog(self.win, 760, 760, parent)

    # ------------------------------------------------------------------
    def _build_ui(self):
        p = self.palette
        head = tk.Frame(self.win, bg=p["card"])
        head.pack(fill="x")
        tk.Frame(head, bg=p["accent"], height=4).pack(fill="x")
        title = "ویرایش حساب" if self.is_edit else "کاربر جدید"
        tk.Label(head, text=title, bg=p["card"], fg=p["text"],
                 anchor="e", font=fa(16, "bold")).pack(
            fill="x", padx=20, pady=(12, 2))
        subtitle = "مجوزها مستقل از نقش نمایشی تعیین می‌شوند."
        tk.Label(head, text=subtitle, bg=p["card"], fg=p["muted"],
                 anchor="e", font=fa(8, "regular")).pack(
            fill="x", padx=20, pady=(0, 10))

        container = tk.Frame(self.win, bg=p["bg"])
        container.pack(fill="both", expand=True, padx=14, pady=10)
        canvas = tk.Canvas(container, bg=p["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(container, orient="vertical",
                           command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="left", fill="y")
        canvas.pack(side="right", fill="both", expand=True)
        body = tk.Frame(canvas, bg=p["bg"])
        body_window = canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind(
            "<Configure>",
            lambda e: canvas.itemconfigure(body_window, width=e.width))
        self.body = body

        self._build_identity(body)
        self._build_platform_status(body)
        if self.is_edit:
            self._build_avatar(body)
        self._build_notes(body)

        btns = tk.Frame(self.win, bg=p["bg"])
        btns.pack(fill="x", padx=16, pady=(0, 12))
        save_btn = pill_button(btns, "ذخیره", command=self._save)
        save_btn.pack(side="left", padx=4, ipadx=18, ipady=4)
        pill_button(btns, "انصراف", command=self.win.destroy).pack(
            side="left", padx=4, ipadx=18, ipady=4)

    def _card(self, parent, title):
        p = self.palette
        card = tk.Frame(parent, bg=p["card"], highlightbackground=p["border"],
                        highlightthickness=1, padx=14, pady=12)
        card.pack(fill="x", pady=(0, 10))
        tk.Label(card, text=title, bg=p["card"], fg=p["text"], anchor="e",
                 font=fa(11, "semibold")).pack(fill="x", pady=(0, 8))
        content = tk.Frame(card, bg=p["card"])
        content.pack(fill="x")
        return content

    def _field(self, parent, row, label, variable, show=""):
        p = self.palette
        tk.Label(parent, text=label, bg=p["card"], fg=p["muted"],
                 anchor="e", font=fa(8, "semibold")).grid(
            row=row, column=1, sticky="e", padx=(0, 8), pady=4)
        entry = ttk.Entry(parent, textvariable=variable, show=show)
        entry.grid(row=row, column=0, sticky="ew", pady=4)
        parent.columnconfigure(0, weight=1)
        return entry

    def _build_identity(self, parent):
        user = self.user_row or {}
        card = self._card(parent, "مشخصات حساب")
        card.columnconfigure(0, weight=1)

        self.username_var = tk.StringVar(value=user.get("username", ""))
        self.username_entry = self._field(
            card, 0, "نام کاربری", self.username_var)
        if self.is_edit:
            self.username_entry.configure(state="disabled")

        self.fullname_var = tk.StringVar(value=user.get("full_name", "") or "")
        self._field(card, 1, "نام و نام خانوادگی", self.fullname_var)

        self.phone_var = tk.StringVar(value=user.get("phone", "") or "")
        self._field(card, 2, "تلفن", self.phone_var)

        self.job_var = tk.StringVar(value=user.get("job_title", "") or "")
        self._field(card, 3, "عنوان شغلی", self.job_var)

        if not self.is_edit:
            self.password_var = tk.StringVar()
            self.password_entry = self._field(
                card, 4, "رمز عبور", self.password_var, show="●")
            tk.Label(card, text="حداقل ۶ کاراکتر", bg=self.palette["card"],
                     fg=self.palette["muted"], anchor="e",
                     font=fa(8, "regular")).grid(
                row=5, column=0, sticky="e", pady=(0, 2))

        # نقش نمایشی
        current_role = user.get("role", "engineer") or "engineer"
        self.role_var = tk.StringVar(
            value=_ROLE_FA.get(current_role, current_role))
        role_frame = tk.Frame(card, bg=self.palette["card"])
        role_frame.grid(row=6, column=0, columnspan=2, sticky="ew", pady=4)
        tk.Label(role_frame, text="نقش نمایشی", bg=self.palette["card"],
                 fg=self.palette["muted"], anchor="e",
                 font=fa(8, "semibold")).pack(side="right", padx=(0, 8))
        role_keys = ["engineer", "viewer"]
        if self.actor is None or perms_module.is_superadmin(self.actor):
            role_keys.append("admin")
        role_values = [_ROLE_FA.get(k, k) for k in role_keys]
        if self.role_var.get() not in role_values:
            role_values.append(self.role_var.get())
        self.role_combo = ttk.Combobox(
            role_frame, textvariable=self.role_var, state="readonly",
            values=role_values, width=16)
        self.role_combo.pack(side="right")
        if self.is_edit:
            self.role_combo.configure(state="disabled")
        tk.Label(role_frame,
                 text="نقش تنها یک برچسب است و مجوزی ایجاد نمی‌کند.",
                 bg=self.palette["card"], fg=self.palette["muted"],
                 font=fa(8, "regular")).pack(side="right", padx=10)

    def _build_platform_status(self, parent):
        p = self.palette
        user = self.user_row or {}
        card = self._card(parent, "پلتفرم، دستگاه و وضعیت")

        self.windows_var = tk.BooleanVar(
            value=bool(int(user.get("platform_windows", 1) or 0)))
        platforms = tk.Frame(card, bg=p["card"])
        platforms.pack(fill="x", pady=3)
        tk.Label(platforms, text="پلتفرم‌های مجاز", bg=p["card"],
                 fg=p["muted"], anchor="e",
                 font=fa(8, "semibold")).pack(side="right", padx=(0, 10))
        ttk.Checkbutton(platforms, text="ویندوز",
                        variable=self.windows_var).pack(side="right", padx=6)

        self.restriction_var = tk.BooleanVar(
            value=bool(int(user.get("device_restriction", 0) or 0)))
        ttk.Checkbutton(
            card, text="دستگاه‌های جدید باید توسط مدیر تأیید شوند",
            variable=self.restriction_var).pack(anchor="e", pady=4)

        status_frame = tk.Frame(card, bg=p["card"])
        status_frame.pack(fill="x", pady=4)
        tk.Label(status_frame, text="وضعیت حساب", bg=p["card"],
                 fg=p["muted"], anchor="e",
                 font=fa(8, "semibold")).pack(side="right", padx=(0, 8))
        current_status = user.get("account_status", "active") or "active"
        self.status_var = tk.StringVar(
            value=_STATUS_LABELS.get(current_status, current_status))
        status_keys = ["active", "disabled", "blocked"]
        if self.is_edit:
            status_keys.append("archived")
        status_values = [_STATUS_LABELS.get(k, k) for k in status_keys]
        if self.status_var.get() not in status_values:
            status_values.append(self.status_var.get())
        self.status_combo = ttk.Combobox(
            status_frame, textvariable=self.status_var, state="readonly",
            values=status_values, width=16)
        self.status_combo.pack(side="right")

        if self.is_edit:
            meta = tk.Frame(card, bg=p["card"])
            meta.pack(fill="x", pady=(8, 0))
            tk.Label(
                meta,
                text=(f"آخرین ورود: "
                      f"{_fmt_time(user.get('last_login'))}"
                      f"    •    ایجاد: {_fmt_time(user.get('created_at'))}"),
                bg=p["card"], fg=p["muted"], anchor="e",
                font=fa(8, "regular")).pack(fill="x")

    def _build_avatar(self, parent):
        p = self.palette
        card = self._card(parent, "تصویر پروفایل")
        row = tk.Frame(card, bg=p["card"])
        row.pack(fill="x")
        self.avatar_label = tk.Label(card, bg=p["card"])
        self.avatar_label.pack(side="right", padx=8)
        self._load_avatar()
        btns = tk.Frame(row, bg=p["card"])
        btns.pack(side="right", fill="x", expand=True)
        ttk.Button(btns, text="انتخاب تصویر",
                   command=self._choose_avatar).pack(anchor="e", pady=3)
        ttk.Button(btns, text="حذف تصویر",
                   command=self._clear_avatar).pack(anchor="e", pady=3)

    def _build_notes(self, parent):
        p = self.palette
        card = self._card(parent, "یادداشت")
        self.notes_text = tk.Text(
            card, height=3, wrap="word", bg=p["card"], fg=p["text"],
            insertbackground=p["text"], relief="flat",
            highlightbackground=p["border"], highlightthickness=1,
            font=fa(9, "regular"))
        self.notes_text.pack(fill="x")
        notes = (self.user_row or {}).get("notes", "") or ""
        self.notes_text.insert("1.0", notes)

    def _load_avatar(self):
        if not self.is_edit:
            return
        user = users_module.get_user(self.user_row["username"])
        image = get_avatar(user, 90)
        if image:
            self.avatar_label.configure(image=image)
            self.avatar_label.image = image
            self._avatar_photo = image
        else:
            self.avatar_label.configure(image="", text="بدون تصویر",
                                        fg=self.palette["muted"])

    def _choose_avatar(self):
        path = filedialog.askopenfilename(
            parent=self.win, title="انتخاب عکس پروفایل",
            filetypes=[("تصویر", "*.png *.jpg *.jpeg *.bmp")])
        if not path:
            return
        self._avatar_source = path
        self._avatar_changed = True
        self._avatar_cleared = False
        try:
            from PIL import Image
            image = Image.open(path).convert("RGBA").resize(
                (90, 90), Image.LANCZOS)
            photo = photo_image(image)
            self.avatar_label.configure(image=photo, text="")
            self.avatar_label.image = photo
            self._avatar_photo = photo
        except Exception:
            pass

    def _clear_avatar(self):
        self._avatar_changed = False
        self._avatar_cleared = True
        self.avatar_label.configure(image="", text="بدون تصویر",
                                    fg=self.palette["muted"])

    def _apply_avatar(self, username):
        if not self.is_edit and not self._avatar_changed:
            return
        if self._avatar_cleared:
            users_module.set_avatar(username, "", actor=self.actor)
            return
        if self._avatar_changed:
            src = Path(getattr(self, "_avatar_source", ""))
            if not src.exists():
                return
            ext = src.suffix.lower() or ".png"
            dest = media_dir() / \
                f"avatar_{username}_{datetime.now().strftime('%Y%m%d%H%M%S')}{ext}"
            shutil.copy(src, dest)
            users_module.set_avatar(username, str(dest), actor=self.actor)

    # ------------------------------------------------------------------
    def _validate(self):
        username = self.username_var.get().strip()
        if not self.is_edit:
            if not username:
                raise ValueError("نام کاربری الزامی است.")
            if " " in username or len(username) < 3:
                raise ValueError(
                    "نام کاربری باید حداقل ۳ کاراکتر و بدون فاصله باشد.")
            password = self.password_var.get()
            if len(password) < 6:
                raise ValueError("رمز عبور باید حداقل ۶ کاراکتر باشد.")
        if not self.windows_var.get():
            raise ValueError("دسترسی ویندوز باید فعال باشد.")
        if not self.is_edit:
            return username, self.password_var.get()
        return username, None

    def _save(self):
        try:
            username, password = self._validate()
            actor = self.actor
            if not actor:
                raise PermissionError(
                    "برای مدیریت حساب‌ها باید با یک حساب معتبر وارد شوید.")
            notes = self.notes_text.get("1.0", "end").strip()
            if self.is_edit:
                users_module.update_profile(
                    username,
                    full_name=self.fullname_var.get().strip(),
                    phone=self.phone_var.get().strip(),
                    job_title=self.job_var.get().strip(),
                    notes=notes,
                    actor=actor,
                )
                fresh = users_module.get_user(username)
                old_windows = bool(int(fresh["platform_windows"] or 0))
                old_restriction = bool(int(fresh["device_restriction"] or 0))
                if (old_windows != self.windows_var.get()
                        or old_restriction != self.restriction_var.get()):
                    users_module.set_platform_access(
                        actor, username,
                        self.windows_var.get(),
                        bool(int(fresh["platform_android"] or 0)),
                        device_restriction=self.restriction_var.get())
                new_status = _STATUS_FA_REV.get(
                    self.status_var.get(), self.status_var.get())
                if (fresh["account_status"] or "active") != new_status:
                    users_module.set_account_status(
                        actor, username, new_status)
                self._apply_avatar(username)
                messagebox.showinfo("موفق", "حساب به‌روزرسانی شد.",
                                    parent=self.win)
                if self.on_done:
                    self.on_done()
                self.win.destroy()
                return

            users_module.create_managed_user(
                actor,
                username=username,
                password=password,
                full_name=self.fullname_var.get().strip(),
                role=_ROLE_FA_REV.get(
                    self.role_var.get(), self.role_var.get()),
                phone=self.phone_var.get().strip(),
                job_title=self.job_var.get().strip(),
                notes=notes,
                platform_windows=self.windows_var.get(),
                platform_android=False,
                account_status=_STATUS_FA_REV.get(
                    self.status_var.get(), self.status_var.get()),
                device_restriction=self.restriction_var.get(),
                permissions_list=list(_BASE_NEW_USER_PERMISSIONS),
            )
            self._apply_avatar(username)
            if self.on_done:
                self.on_done()
            messagebox.showinfo(
                "موفق",
                f"حساب «{username}» ساخته شد.\n"
                "برای دسترسی بیشتر، مجوزهای اختصاصی را تنظیم کنید.",
                parent=self.win)
            if messagebox.askyesno(
                    "ادامه",
                    "مجوزهای این حساب را اکنون تنظیم می‌کنید؟",
                    parent=self.win):
                fresh = users_module.get_user(username)
                dlg = PermissionsDialog(self.win, username, fresh,
                                        on_done=self.on_done)
                self.win.wait_window(dlg.win)
            if messagebox.askyesno(
                    "ساخت پیوسته",
                    "کاربر دیگری هم می‌سازید؟",
                    parent=self.win):
                self._reset_form()
            else:
                self.win.destroy()
        except Exception as exc:
            messagebox.showerror("خطا", str(exc), parent=self.win)

    def _reset_form(self):
        self.username_var.set("")
        self.fullname_var.set("")
        self.phone_var.set("")
        self.job_var.set("")
        if hasattr(self, "password_var"):
            self.password_var.set("")
        self.notes_text.delete("1.0", "end")
        self.windows_var.set(True)
        self.restriction_var.set(False)
        self.status_var.set(_STATUS_LABELS["active"])
        self.role_var.set(_ROLE_FA["engineer"])
        try:
            self.username_entry.focus_set()
        except Exception:
            pass
