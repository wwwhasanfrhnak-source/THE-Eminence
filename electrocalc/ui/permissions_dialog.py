"""پنجره گروه‌بندی‌شده تنظیم مجوزهای کاربر."""

import tkinter as tk
from tkinter import ttk, messagebox

from electrocalc.auth import catalog
from electrocalc.auth import permissions as perms_module
from electrocalc.auth import security
from electrocalc.ui.font_system import fa
from electrocalc.config import constants as C
from electrocalc.ui.design_system import apply_icon, fit_dialog, pill_button
from electrocalc.ui.premium_components import family_of, harmonize_dialog
from electrocalc.config.themes import active_palette


class PermissionsDialog:
    def __init__(self, parent, username: str, user_row, on_done=None):
        self.username = username
        self.user_row = user_row
        self.on_done = on_done
        self.palette = active_palette()
        self.family = family_of(self.palette)
        self.vars = {}
        self._items = []
        self._groups = []
        self._actor = security.current_actor()
        self._is_target_superadmin = perms_module.is_superadmin(user_row)
        self._can_edit = self._check_can_edit()

        self.win = tk.Toplevel(parent)
        self.win.title(f"مجوزهای {username}")
        self.win.minsize(680, 520)
        self.win.transient(parent)
        self.win.grab_set()
        self._center(parent)
        self._build_ui()
        self._apply_filter()
        harmonize_dialog(self.win, self.palette, header=False)

    def _check_can_edit(self):
        if self._is_target_superadmin:
            return False
        if self._actor is None:
            return True
        if not perms_module.has_permission(self._actor, "users.permissions"):
            return False
        return perms_module.can_manage_user(self._actor, self.user_row)

    def _center(self, parent):
        self.win.update_idletasks()
        fit_dialog(self.win, 820, 720, parent)

    # ------------------------------------------------------------------
    # ساخت رابط
    # ------------------------------------------------------------------
    def _build_ui(self):
        p = self.palette
        header = tk.Frame(self.win, bg=p["card"])
        header.pack(fill="x")
        tk.Frame(header, bg=p["accent"], height=4).pack(fill="x")

        title_box = tk.Frame(header, bg=p["card"])
        title_box.pack(fill="x", padx=22, pady=(14, 12))
        tk.Label(
            title_box, text="مدیریت مجوزهای کاربر",
            bg=p["card"], fg=p["text"], anchor="e",
            font=fa(16, "bold"),
        ).pack(anchor="e")
        full_name = self.user_row["full_name"] or self.user_row["username"]
        if self._is_target_superadmin:
            role_label = "مدیر اصلی"
        else:
            role_label = {"admin": "مدیر", "engineer": "مهندس",
                          "viewer": "ناظر"}.get(
                self.user_row["role"], self.user_row["role"] or "")
        subtitle = f"{full_name}  —  {self.user_row['username']}"
        if role_label:
            subtitle += f"  •  {role_label}"
        tk.Label(
            title_box, text=subtitle, bg=p["card"], fg=p["muted"],
            anchor="e", font=fa(9, "regular"),
        ).pack(anchor="e", pady=(4, 0))

        # نوار جست‌وجو و ابزارها
        tools = tk.Frame(self.win, bg=p["bg"])
        tools.pack(fill="x", padx=18, pady=(12, 8))

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._apply_filter())
        search_box = tk.Frame(
            tools, bg=p["card"], highlightbackground=p["border"],
            highlightthickness=1, padx=8, pady=4,
        )
        search_box.pack(side="left", fill="x", expand=True)
        tk.Label(search_box, text="🔎", bg=p["card"], fg=p["muted"]).pack(
            side="right", padx=(0, 6))
        ttk.Entry(search_box, textvariable=self.search_var).pack(
            side="right", fill="x", expand=True)

        self.count_label = tk.Label(
            tools, text="", bg=p["bg"], fg=p["muted"],
            font=fa(9, "semibold"))
        self.count_label.pack(side="right", padx=12)

        ttk.Button(tools, text="✅ انتخاب همه",
                   command=self._select_all).pack(side="right", padx=4)
        ttk.Button(tools, text="❌ حذف همه",
                   command=self._clear_all).pack(side="right", padx=4)

        if self._is_target_superadmin:
            self._notice(
                "این حساب مدیر اصلی است و به‌طور خودکار همه مجوزها را دارد.",
                p["danger"])
        elif not self._can_edit:
            self._notice(
                "شما مجوز تغییر مجوزهای این حساب را ندارید؛ حالت نمایش فقط خواندنی است.",
                p["danger"])
        elif self._actor and not perms_module.is_superadmin(self._actor):
            self._notice(
                "فقط مجوزهایی قابل اعطاست که خود شما نیز دارای آن هستید.",
                p["muted"])

        # ناحیه اسکرول
        container = tk.Frame(self.win, bg=p["bg"])
        container.pack(fill="both", expand=True, padx=18)
        self.canvas = tk.Canvas(container, bg=p["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(container, orient="vertical",
                           command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="left", fill="y")
        self.canvas.pack(side="right", fill="both", expand=True)

        self.inner = tk.Frame(self.canvas, bg=p["bg"])
        self._inner_window = self.canvas.create_window(
            (0, 0), window=self.inner, anchor="nw")
        self.inner.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfigure(self._inner_window,
                                                width=e.width))
        self._build_groups()

        # دکمه‌ها
        btns = tk.Frame(self.win, bg=p["bg"])
        btns.pack(fill="x", pady=12, padx=18)
        if self._can_edit:
            save_btn = pill_button(btns, "ذخیره", command=self._save)
            save_btn.pack(side="left", padx=4, ipadx=20, ipady=4)
        ttk.Button(btns, text="بستن", command=self.win.destroy).pack(
            side="left", padx=4, ipadx=20, ipady=4)
        self._update_count()

    def _notice(self, text, color):
        p = self.palette
        frame = tk.Frame(self.win, bg=p["card"], padx=12, pady=7,
                         highlightbackground=p["border"], highlightthickness=1)
        frame.pack(fill="x", padx=18, pady=(0, 6))
        tk.Label(frame, text=text, bg=p["card"], fg=color, anchor="e",
                 font=fa(9, "regular")).pack(fill="x")

    def _ordered_groups(self):
        groups = perms_module.list_permission_groups()
        order = {
            category: index
            for index, (category, _title, _items)
            in enumerate(catalog.PERMISSION_GROUPS)
        }
        groups.sort(key=lambda g: order.get(g["category"], 999))
        return groups

    def _build_groups(self):
        p = self.palette
        explicit = perms_module.get_explicit_permissions(self.user_row)
        if self._is_target_superadmin:
            explicit = set(catalog.ALL_PERMISSIONS)

        for group in self._ordered_groups():
            items = group["items"]
            if not items:
                continue
            card = tk.Frame(
                self.inner, bg=p["card"], highlightbackground=p["border"],
                highlightthickness=1)
            card.pack(fill="x", pady=(0, 10), padx=2)

            head = tk.Frame(card, bg=p["surface_alt"])
            head.pack(fill="x")
            tk.Frame(head, bg=p["accent"], width=4).pack(
                side="right", fill="y")
            title_box = tk.Frame(head, bg=p["surface_alt"])
            title_box.pack(side="right", fill="x", expand=True,
                           padx=(10, 10), pady=7)
            tk.Label(
                title_box, text=group["title"], bg=p["surface_alt"],
                fg=p["text"], anchor="e",
                font=fa(11, "semibold"),
            ).pack(anchor="e")

            actions = tk.Frame(head, bg=p["surface_alt"])
            actions.pack(side="left", padx=8)
            if self._can_edit:
                ttk.Button(actions, text="همه", width=5,
                           command=lambda g=group: self._set_group(g, True)
                           ).pack(side="left", padx=2)
                ttk.Button(actions, text="هیچ", width=5,
                           command=lambda g=group: self._set_group(g, False)
                           ).pack(side="left", padx=2)

            body = tk.Frame(card, bg=p["card"])
            body.pack(fill="x", padx=14, pady=(4, 8))

            group_record = {"frame": card, "body": body, "items": []}
            for item in items:
                key = item["key"]
                var = tk.BooleanVar(value=key in explicit)
                self.vars[key] = var
                var.trace_add("write", lambda *_: self._update_count())
                cb = ttk.Checkbutton(
                    body, text=item["label"], variable=var,
                    state=("normal" if self._can_edit else "disabled"),
                )
                cb.pack(anchor="e", fill="x", pady=1)
                record = {
                    "key": key,
                    "label": item["label"],
                    "help": item.get("help_text", "") or "",
                    "checkbox": cb,
                }
                group_record["items"].append(record)
                self._items.append(record)
            self._groups.append(group_record)

    # ------------------------------------------------------------------
    # رفتار
    # ------------------------------------------------------------------
    def _apply_filter(self):
        query = (self.search_var.get() or "").strip().lower() \
            if hasattr(self, "search_var") else ""
        for group in self._groups:
            visible = 0
            for item in group["items"]:
                haystack = " ".join((
                    item["key"], item["label"], item["help"],
                )).lower()
                match = (not query) or (query in haystack)
                if match:
                    item["checkbox"].pack(anchor="e", fill="x", pady=1)
                    visible += 1
                else:
                    item["checkbox"].pack_forget()
            if visible:
                group["frame"].pack(fill="x", pady=(0, 10), padx=2)
            else:
                group["frame"].pack_forget()
        try:
            self.inner.update_idletasks()
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        except tk.TclError:
            pass
        self._update_count()

    def _set_group(self, group, value):
        for item in group["items"]:
            self.vars[item["key"]].set(value)

    def _select_all(self):
        if not self._can_edit:
            return
        for var in self.vars.values():
            var.set(True)

    def _clear_all(self):
        if not self._can_edit:
            return
        for var in self.vars.values():
            var.set(False)

    def _update_count(self):
        if not hasattr(self, "count_label"):
            return
        selected = sum(1 for var in self.vars.values() if var.get())
        total = len(self.vars)
        self.count_label.config(text=f"{selected} از {total} مجوز")

    def _save(self):
        if not self._can_edit:
            messagebox.showwarning(
                "عدم دسترسی", "شما اجازه تغییر این مجوزها را ندارید.",
                parent=self.win)
            return
        selected = [key for key, var in self.vars.items() if var.get()]
        try:
            if self._actor:
                perms_module.set_permissions_managed(
                    self._actor, self.username, selected)
            else:
                perms_module.set_permissions(self.username, selected)
            messagebox.showinfo("موفق", "مجوزها ذخیره شد.", parent=self.win)
            if self.on_done:
                self.on_done()
            self.win.destroy()
        except Exception as e:
            messagebox.showerror("خطا", str(e), parent=self.win)
