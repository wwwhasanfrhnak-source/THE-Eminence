"""دیالوگ‌های نشست‌ها، دستگاه‌ها و فعالیت یک کاربر."""

import tkinter as tk
from tkinter import ttk, messagebox

from electrocalc.auth import catalog, security, sessions
from electrocalc.auth import users as users_module
from electrocalc.config.themes import active_palette
from electrocalc.core import audit
from electrocalc.ui.premium_components import family_of, harmonize_dialog
from electrocalc.ui.font_system import fa
from electrocalc.ui.design_system import fit_dialog, pill_button


_PLATFORM_FA = {"windows": "ویندوز", "android": "اندروید"}
_DEVICE_STATUS_FA = {
    "allowed": "مجاز",
    "pending": "در انتظار تأیید",
    "blocked": "مسدود",
}


def _fmt_time(value):
    if not value:
        return "—"
    text = str(value)
    try:
        return text[:16].replace("T", " ")
    except Exception:
        return text


def _configure_tree(tree, columns, headings, widths):
    tree.configure(columns=columns, show="headings")
    for key, heading, width in zip(columns, headings, widths):
        tree.heading(key, text=heading)
        tree.column(key, width=width, anchor="center")


class SessionsDialog:
    """نشست‌های فعال/تاریخی و دستگاه‌های مجاز یک حساب."""

    def __init__(self, parent, username, on_done=None):
        self.username = username
        self.on_done = on_done
        self.palette = active_palette()
        self.family = family_of(self.palette)
        self.actor = security.current_actor()

        self.win = tk.Toplevel(parent)
        self.win.title(f"نشست‌ها و دستگاه‌های {username}")
        w, h = fit_dialog(self.win, 940, 620, parent)
        self.win.minsize(min(780, w), min(500, h))
        self.win.transient(parent)
        self.win.grab_set()
        self._build_ui()
        harmonize_dialog(self.win, self.palette, header=False)
        self.refresh()

    def _build_ui(self):
        p = self.palette
        head = tk.Frame(self.win, bg=p["card"])
        head.pack(fill="x")
        tk.Frame(head, bg=p["accent"], height=4).pack(fill="x")
        tk.Label(
            head, text=f"نشست‌ها و دستگاه‌های {self.username}",
            bg=p["card"], fg=p["text"], anchor="e",
            font=fa(15, "bold"),
        ).pack(fill="x", padx=20, pady=12)

        self.nb = ttk.Notebook(self.win)
        self.nb.pack(fill="both", expand=True, padx=14, pady=10)
        self.sessions_tab = tk.Frame(self.nb, bg=p["bg"])
        self.devices_tab = tk.Frame(self.nb, bg=p["bg"])
        self.nb.add(self.sessions_tab, text="  نشست‌ها  ")
        self.nb.add(self.devices_tab, text="  دستگاه‌ها  ")
        self._build_sessions()
        self._build_devices()

        bottom = tk.Frame(self.win, bg=p["bg"])
        bottom.pack(fill="x", padx=16, pady=(0, 10))
        ttk.Button(bottom, text="بروزرسانی", command=self.refresh).pack(
            side="left", padx=4)
        ttk.Button(bottom, text="بستن", command=self.win.destroy).pack(
            side="left", padx=4)

    def _build_sessions(self):
        p = self.palette
        bar = tk.Frame(self.sessions_tab, bg=p["bg"])
        bar.pack(fill="x", pady=8, padx=6)
        ttk.Button(bar, text="لغو نشست انتخابی",
                   command=self._revoke_selected).pack(side="right", padx=3)
        ttk.Button(bar, text="لغو همه نشست‌های کاربر",
                   command=self._revoke_all).pack(side="right", padx=3)
        self.sessions_show_all = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            bar, text="نمایش نشست‌های پایان‌یافته",
            variable=self.sessions_show_all,
            command=self.refresh,
        ).pack(side="left", padx=8)

        frame = tk.Frame(self.sessions_tab, bg=p["bg"])
        frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        cols = ("id", "platform", "device", "started", "last", "expires",
                "status")
        self.sessions_tree = ttk.Treeview(frame, columns=cols, show="headings",
                                          height=12)
        _configure_tree(
            self.sessions_tree, cols,
            ("#", "پلتفرم", "دستگاه", "شروع", "آخرین فعالیت", "انقضا",
             "وضعیت"),
            (45, 80, 190, 120, 120, 120, 90),
        )
        sb = ttk.Scrollbar(frame, orient="vertical",
                           command=self.sessions_tree.yview)
        self.sessions_tree.configure(yscrollcommand=sb.set)
        sb.pack(side="left", fill="y")
        self.sessions_tree.pack(side="right", fill="both", expand=True)

    def _build_devices(self):
        p = self.palette
        bar = tk.Frame(self.devices_tab, bg=p["bg"])
        bar.pack(fill="x", pady=8, padx=6)
        pill_button(bar, "تأیید دستگاه", command=self._approve_device).pack(side="right", padx=3)
        ttk.Button(bar, text="مسدودکردن", command=self._block_device
                   ).pack(side="right", padx=3)
        ttk.Button(bar, text="لغو نشست‌های دستگاه",
                   command=self._revoke_device).pack(side="right", padx=3)

        frame = tk.Frame(self.devices_tab, bg=p["bg"])
        frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        cols = ("id", "platform", "name", "device", "first", "last",
                "status")
        self.devices_tree = ttk.Treeview(frame, columns=cols, show="headings",
                                         height=12)
        _configure_tree(
            self.devices_tree, cols,
            ("#", "پلتفرم", "نام دستگاه", "شناسه", "اولین اتصال",
             "آخرین اتصال", "وضعیت"),
            (45, 80, 180, 220, 120, 120, 100),
        )
        sb = ttk.Scrollbar(frame, orient="vertical",
                           command=self.devices_tree.yview)
        self.devices_tree.configure(yscrollcommand=sb.set)
        sb.pack(side="left", fill="y")
        self.devices_tree.pack(side="right", fill="both", expand=True)

    # ------------------------------------------------------------------
    def refresh(self):
        try:
            rows = sessions.list_sessions(
                username=self.username,
                active_only=not self.sessions_show_all.get(),
            )
        except Exception as exc:
            messagebox.showerror("خطا", str(exc), parent=self.win)
            rows = []
        for item in self.sessions_tree.get_children():
            self.sessions_tree.delete(item)
        for row in rows:
            status = "فعال" if row.get("is_active") else "پایان‌یافته"
            self.sessions_tree.insert("", "end", iid=str(row["id"]), values=(
                row["id"],
                _PLATFORM_FA.get(row["platform"], row["platform"]),
                row.get("device_name") or row.get("device_id") or "—",
                _fmt_time(row.get("started_at")),
                _fmt_time(row.get("last_seen")),
                _fmt_time(row.get("expires_at")),
                status,
            ))

        try:
            devices = [dict(row) for row in sessions.list_devices(self.username)]
        except Exception as exc:
            messagebox.showerror("خطا", str(exc), parent=self.win)
            devices = []
        for item in self.devices_tree.get_children():
            self.devices_tree.delete(item)
        for row in devices:
            self.devices_tree.insert("", "end", iid=str(row["id"]), values=(
                row["id"],
                _PLATFORM_FA.get(row["platform"], row["platform"]),
                row.get("device_name") or "—",
                row.get("device_id") or "—",
                _fmt_time(row.get("first_seen")),
                _fmt_time(row.get("last_seen")),
                _DEVICE_STATUS_FA.get(row["status"], row["status"]),
            ))

    def _selected_session(self):
        selection = self.sessions_tree.selection()
        if not selection:
            messagebox.showwarning("انتخاب نشست",
                                   "اول یک نشست را انتخاب کنید.",
                                   parent=self.win)
            return None
        return int(selection[0])

    def _selected_device(self):
        selection = self.devices_tree.selection()
        if not selection:
            messagebox.showwarning("انتخاب دستگاه",
                                   "اول یک دستگاه را انتخاب کنید.",
                                   parent=self.win)
            return None
        row_id = int(selection[0])
        for row in sessions.list_devices(self.username):
            if int(row["id"]) == row_id:
                return row
        return None

    def _revoke_selected(self):
        session_id = self._selected_session()
        if session_id is None:
            return
        if not messagebox.askyesno("تأیید", "این نشست لغو شود؟",
                                   parent=self.win):
            return
        try:
            actor = self.actor
            sessions.revoke_session(
                session_id,
                revoked_by=(actor["username"] if actor else "system"),
                reason="revoked_from_user_panel",
                actor=actor,
            )
            self.refresh()
        except Exception as exc:
            messagebox.showerror("خطا", str(exc), parent=self.win)

    def _revoke_all(self):
        if not messagebox.askyesno(
                "تأیید", f"همه نشست‌های «{self.username}» لغو شود؟",
                parent=self.win):
            return
        try:
            actor = self.actor
            sessions.revoke_user_sessions(
                self.username,
                revoked_by=(actor["username"] if actor else "system"),
                reason="revoked_from_user_panel",
                actor=actor,
            )
            self.refresh()
            if self.on_done:
                self.on_done()
        except Exception as exc:
            messagebox.showerror("خطا", str(exc), parent=self.win)

    def _set_device(self, status):
        device = self._selected_device()
        if not device:
            return
        if not self.actor:
            messagebox.showerror("خطا", "برای این عملیات باید وارد شوید.",
                                 parent=self.win)
            return
        try:
            sessions.set_device_status(
                self.actor, int(device["id"]), status)
            self.refresh()
        except Exception as exc:
            messagebox.showerror("خطا", str(exc), parent=self.win)

    def _approve_device(self):
        self._set_device("allowed")

    def _block_device(self):
        self._set_device("blocked")

    def _revoke_device(self):
        device = self._selected_device()
        if not device:
            return
        if not messagebox.askyesno(
                "تأیید", "نشست‌های این دستگاه لغو شود؟", parent=self.win):
            return
        try:
            actor = self.actor
            sessions.revoke_device_sessions(
                self.username, device["platform"], device["device_id"],
                revoked_by=(actor["username"] if actor else "system"),
                actor=actor,
            )
            self.refresh()
        except Exception as exc:
            messagebox.showerror("خطا", str(exc), parent=self.win)


class ActivityDialog:
    """فعالیت‌های ثبت‌شده یک کاربر از Audit Log."""

    def __init__(self, parent, username, on_done=None):
        self.username = username
        self.on_done = on_done
        self.palette = active_palette()
        self.family = family_of(self.palette)

        self.win = tk.Toplevel(parent)
        self.win.title(f"فعالیت‌های {username}")
        w, h = fit_dialog(self.win, 980, 620, parent)
        self.win.minsize(min(780, w), min(500, h))
        self.win.transient(parent)
        self.win.grab_set()
        self._build_ui()
        harmonize_dialog(self.win, self.palette, header=False)
        self.refresh()

    def _build_ui(self):
        p = self.palette
        head = tk.Frame(self.win, bg=p["card"])
        head.pack(fill="x")
        tk.Frame(head, bg=p["accent"], height=4).pack(fill="x")
        tk.Label(
            head, text=f"فعالیت‌های {self.username}",
            bg=p["card"], fg=p["text"], anchor="e",
            font=fa(15, "bold"),
        ).pack(fill="x", padx=20, pady=12)

        bar = tk.Frame(self.win, bg=p["bg"])
        bar.pack(fill="x", padx=16, pady=8)
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._debounced())
        ttk.Entry(bar, textvariable=self.search_var).pack(
            side="right", fill="x", expand=True, padx=(6, 0))
        tk.Label(bar, text="جست‌وجو در فعالیت‌ها", bg=p["bg"],
                 fg=p["muted"], font=fa(9, "regular")).pack(side="right")
        ttk.Button(bar, text="بروزرسانی", command=self.refresh).pack(
            side="left", padx=4)

        frame = tk.Frame(self.win, bg=p["bg"])
        frame.pack(fill="both", expand=True, padx=16, pady=(0, 6))
        cols = ("time", "action", "status", "platform", "ip", "description")
        self.tree = ttk.Treeview(frame, columns=cols, show="headings",
                                 height=16)
        _configure_tree(
            self.tree, cols,
            ("زمان", "رویداد", "نتیجه", "پلتفرم", "آی‌پی", "توضیح"),
            (125, 150, 80, 80, 100, 380),
        )
        self.tree.column("description", anchor="e")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="left", fill="y")
        self.tree.pack(side="right", fill="both", expand=True)

        bottom = tk.Frame(self.win, bg=p["bg"])
        bottom.pack(fill="x", padx=16, pady=(0, 10))
        self.count_label = tk.Label(bottom, text="", bg=p["bg"],
                                    fg=p["muted"],
                                    font=fa(9, "semibold"))
        self.count_label.pack(side="right")
        ttk.Button(bottom, text="بستن", command=self.win.destroy).pack(
            side="left", padx=4)

    def _debounced(self):
        job = getattr(self, "_job", None)
        if job:
            try:
                self.win.after_cancel(job)
            except Exception:
                pass
        self._job = self.win.after(300, self.refresh)

    def refresh(self):
        self._job = None
        try:
            rows = users_module.list_user_activity(
                self.username, limit=500,
                search=(self.search_var.get() or "").strip(),
            )
        except Exception as exc:
            messagebox.showerror("خطا", str(exc), parent=self.win)
            rows = []
        for item in self.tree.get_children():
            self.tree.delete(item)
        for row in rows:
            self.tree.insert("", "end", values=(
                _fmt_time(row["created_at"]),
                audit.ACTIONS.get(row["action"], row["action"]),
                row["status"] or "—",
                _PLATFORM_FA.get(row["platform"], row["platform"] or "—"),
                row["ip_address"] or "—",
                row["description"] or "",
            ))
        self.count_label.config(text=f"{len(rows)} رویداد")
