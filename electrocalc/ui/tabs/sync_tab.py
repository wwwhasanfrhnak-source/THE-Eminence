"""PIN-authenticated LAN synchronization interface (light theme)."""

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from electrocalc.config import constants as C
from electrocalc.core import lan_sync
from electrocalc.core.lan_sync import LanSyncService
from electrocalc.ui.design_system import (
    ACTION_ICONS, AnimatedButton, TOKENS, icon_button,
)
from electrocalc.ui.premium_components import PageHeader, SurfaceCard, family_of
from electrocalc.ui.scrollable_frame import ScrollableFrame


class SyncTab(tk.Frame):
    """Discover, pair with, and synchronize another app instance on the LAN."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=app.palette["bg"])
        self.app = app
        self.palette = dict(app.palette)
        self.palette.setdefault("entry", app.palette["card"])
        self._events = queue.Queue()
        self._destroyed = False
        self._busy = False
        self._scanning = False
        self._peers = {}
        self._paired_peer = None
        self._pair_token = None
        self._selected_peer_id = None
        self._poll_job = None
        self._service = LanSyncService()

        self._build_ui()
        self._poll_job = self.after(100, self._poll_events)
        self._start_service()

    def _build_ui(self):
        p = self.palette
        self.scroll = ScrollableFrame(self, padding=22, bg=p["bg"])
        self.scroll.pack(fill="both", expand=True)
        body = self.scroll.inner

        header = PageHeader(
            body, p,
            title="همگام‌سازی شبکه محلی",
            subtitle=(
                "کشف دستگاه‌ها و تبادل دوطرفه روی HTTPS؛ "
                "رمزنگاری TLS 1.2 یا بالاتر"
            ),
            eyebrow="اتصال و تبادل",
        )
        header.pack(fill="x", pady=(0, 15))

        # ==================== کارت اطلاعات دستگاه ====================
        local_body = self._make_card(body, "اطلاعات این دستگاه", "◉")
        self.device_label = tk.Label(
            local_body, text="شناسه دستگاه: در حال آماده‌سازی...",
            bg=p["card"], fg=p["muted"], font=(TOKENS["font_family"], 9),
            anchor="e",
        )
        self.device_label.pack(fill="x", pady=(0, 6))
        tk.Label(
            local_body,
            text="آدرس‌های IPv4 این دستگاه (هر مهندس از IP شبکه خودش استفاده کند):",
            bg=p["card"], fg=p["muted"], font=(TOKENS["font_family"], 8),
            anchor="e",
        ).pack(fill="x")
        self.ip_label = tk.Label(
            local_body, text="IPهای محلی: —", bg=p["card"], fg=p["text"],
            font=(TOKENS["font_family"], 10), anchor="e", justify="right",
            wraplength=760,
        )
        self.ip_label.pack(fill="x", pady=(3, 6))
        local_row = tk.Frame(local_body, bg=p["card"])
        local_row.pack(fill="x")
        tk.Label(
            local_row, text="PIN:", bg=p["card"], fg=p["muted"],
            font=(TOKENS["font_family"], 9, "bold"),
        ).pack(side="right", padx=(14, 5))
        self.pin_label = tk.Label(
            local_row, text="------", bg=p["card"], fg=p["accent"],
            font=(TOKENS["font_mono"], 15, "bold"),
        )
        self.pin_label.pack(side="right", padx=(0, 12))
        self.port_label = tk.Label(
            local_row, text=f"درگاه: —    •    نسخه: {C.APP_VERSION}",
            bg=p["card"], fg=p["muted"],
            font=(TOKENS["font_family"], 8),
        )
        self.port_label.pack(side="left", padx=(8, 0))
        icon_button(
            local_row, "refresh", self._generate_pin,
        ).pack(side="left")
        tk.Button(
            local_body, text="↻  به‌روزرسانی آدرس‌های شبکه",
            command=self._refresh_network,
            bg=p["card"], fg=p["accent"], activebackground=p["bg"],
            activeforeground=p["accent"], relief="flat", bd=0,
            cursor="hand2", font=(TOKENS["font_family"], 8, "bold"),
            anchor="e",
        ).pack(fill="x", pady=(4, 0))

        # ==================== کارت امنیت ارتباط ====================
        security_body = self._make_card(body, "امنیت ارتباط (TLS)", "🔒")
        self.tls_cert_label = self._tls_row(security_body, "گواهی سرور:")
        self.tls_key_label = self._tls_row(security_body, "کلید خصوصی:")
        self.tls_ca_label = self._tls_row(security_body, "مرجع اعتماد (CA):")
        tk.Label(
            security_body,
            text="پروتکل: HTTPS اجباری — TLS 1.2 یا بالاتر",
            bg=p["card"], fg=p["success"],
            font=(TOKENS["font_family"], 9, "bold"), anchor="e",
        ).pack(fill="x", pady=(2, 8))
        tls_actions = tk.Frame(security_body, bg=p["card"])
        tls_actions.pack(fill="x")
        tk.Button(
            tls_actions, text="↻  راه‌اندازی دوباره سرویس",
            command=self._restart_service,
            bg=p["card"], fg=p["accent"], activebackground=p["bg"],
            activeforeground=p["accent"], relief="flat", bd=0,
            cursor="hand2", font=(TOKENS["font_family"], 8, "bold"),
            anchor="w",
        ).pack(side="left")
        for text, command in (
            ("حذف CA", self._clear_ca),
            ("انتخاب CA…", self._choose_ca),
            ("انتخاب کلید…", self._choose_key),
            ("انتخاب گواهی…", self._choose_cert),
        ):
            tk.Button(
                tls_actions, text=text, command=command,
                bg=p["bg"], fg=p["accent"], activebackground=p["card"],
                activeforeground=p["accent"], relief="flat", bd=0,
                cursor="hand2", font=(TOKENS["font_family"], 8, "bold"),
                padx=8, pady=3,
            ).pack(side="right", padx=(0, 6))
        self._refresh_tls_status()

        # ==================== کارت دستگاه‌های شبکه ====================
        discovery_body = self._make_card(body, "دستگاه‌های شبکه", "⌕")
        discovery_top = tk.Frame(discovery_body, bg=p["card"])
        discovery_top.pack(fill="x", pady=(0, 8))
        self.scan_button = icon_button(
            discovery_top, "loupe.png", self._scan_network,
        )
        self.scan_button.pack(side="right")
        tk.Label(
            discovery_top, text="IP  ·  نام دستگاه  ·  شناسه  ·  نسخه",
            bg=p["card"], fg=p["muted"],
            font=(TOKENS["font_family"], 9), anchor="e",
        ).pack(side="left", padx=8)

        style = ttk.Style(self)
        style.configure(
            "LanSync.Treeview",
            background=p["card"], foreground=p["text"],
            fieldbackground=p["card"], rowheight=30,
            bordercolor=p["border"], font=(TOKENS["font_family"], 9),
        )
        style.configure(
            "LanSync.Treeview.Heading",
            background=p["bg"], foreground=p["muted"],
            font=(TOKENS["font_family"], 9, "bold"),
        )
        style.map(
            "LanSync.Treeview",
            background=[("selected", p["accent"])],
            foreground=[("selected", p.get("accent_contrast", "#FFFFFF"))],
        )
        tree_frame = tk.Frame(discovery_body, bg=p["border"], padx=1, pady=1)
        tree_frame.pack(fill="x")
        self.peer_tree = ttk.Treeview(
            tree_frame,
            columns=("ip", "hostname", "device_id", "version"),
            show="headings",
            height=5,
            selectmode="browse",
            style="LanSync.Treeview",
        )
        self.peer_tree.heading("ip", text="IP")
        self.peer_tree.heading("hostname", text="نام دستگاه")
        self.peer_tree.heading("device_id", text="شناسه دستگاه")
        self.peer_tree.heading("version", text="نسخه")
        self.peer_tree.column("ip", width=130, anchor="center")
        self.peer_tree.column("hostname", width=170, anchor="center")
        self.peer_tree.column("device_id", width=240, anchor="center")
        self.peer_tree.column("version", width=70, anchor="center")
        tree_scroll = ttk.Scrollbar(
            tree_frame, orient="vertical", command=self.peer_tree.yview,
        )
        self.peer_tree.configure(yscrollcommand=tree_scroll.set)
        self.peer_tree.pack(side="right", fill="x", expand=True)
        tree_scroll.pack(side="left", fill="y")
        self.peer_tree.bind("<<TreeviewSelect>>", self._select_peer)

        # ==================== کارت اتصال با PIN ====================
        connection_body = self._make_card(body, "اتصال با PIN", "◇")
        tk.Label(
            connection_body,
            text=(
                "PIN فقط جفت‌سازی را تأیید می‌کند. محتوای ارتباط با TLS "
                "(حداقل نسخه ۱.۲) رمزنگاری می‌شود و گواهی سرور اعتبارسنجی "
                "می‌گردد."
            ),
            bg=p["card"], fg=p["muted"],
            font=(TOKENS["font_family"], 9),
            anchor="e", justify="right", wraplength=760,
        ).pack(fill="x", pady=(0, 8))
        connect_row = tk.Frame(connection_body, bg=p["card"])
        connect_row.pack(fill="x")
        self.connect_button = icon_button(
            connect_row, "permissions", self._connect_peer,
        )
        self.connect_button.pack(side="right")
        tk.Label(
            connect_row, text="PIN دستگاه انتخاب‌شده:",
            bg=p["card"], fg=p["text"],
            font=(TOKENS["font_family"], 9),
        ).pack(side="right", padx=(0, 10))
        self.peer_pin_var = tk.StringVar()
        self.peer_pin_entry = tk.Entry(
            connect_row, textvariable=self.peer_pin_var, width=12,
            justify="center", show="•", bg=p["entry"], fg=p["text"],
            insertbackground=p["text"], relief="flat",
            highlightthickness=1, highlightbackground=p["border"],
            highlightcolor=p["accent"], font=(TOKENS["font_mono"], 12),
        )
        self.peer_pin_entry.pack(side="right", padx=6, ipady=5)
        self.connection_status = tk.Label(
            connection_body, text="دستگاهی انتخاب نشده است",
            bg=p["card"], fg=p["muted"],
            font=(TOKENS["font_family"], 9), anchor="e",
        )
        self.connection_status.pack(fill="x", pady=(8, 0))

        # ==================== کارت تبادل اطلاعات با فایل ====================
        file_body = self._make_card(body, "تبادل اطلاعات با فایل (راه دور)", "📦")
        tk.Label(
            file_body,
            text=(
                "برای دستگاهی که روی شبکه نیست، کل اطلاعات (پروژه‌ها، "
                "کاربران، گزارش‌ها و…) را در یک فایل رمزشده بفرستید. "
                "ورود فایل، اطلاعات فعلی دستگاه را جایگزین می‌کند."
            ),
            bg=p["card"], fg=p["muted"],
            font=(TOKENS["font_family"], 9), anchor="e",
            justify="right", wraplength=760,
        ).pack(fill="x", pady=(0, 8))
        file_row = tk.Frame(file_body, bg=p["card"])
        file_row.pack(fill="x")
        AnimatedButton(
            file_row, ACTION_ICONS["download"], text="ورود اطلاعات از فایل",
            command=self._import_data_file,
            bg=p["success"], fg="#FFFFFF", padx=12, pady=6,
            font=(TOKENS["font_family"], 9, "bold"),
        ).pack(side="right", padx=(6, 0))
        AnimatedButton(
            file_row, ACTION_ICONS["upload"], text="ساخت فایل اطلاعات",
            command=self._export_data_file,
            bg=p["accent"], fg="#FFFFFF", padx=12, pady=6,
            font=(TOKENS["font_family"], 9, "bold"),
        ).pack(side="right")

        update_row = tk.Frame(file_body, bg=p["card"])
        update_row.pack(fill="x", pady=(8, 0))
        AnimatedButton(
            update_row, ACTION_ICONS["download"], text="ورود فایل به‌روزرسانی",
            command=self._import_update_file,
            bg=p["success"], fg="#FFFFFF", padx=12, pady=6,
            font=(TOKENS["font_family"], 9, "bold"),
        ).pack(side="right", padx=(6, 0))
        AnimatedButton(
            update_row, ACTION_ICONS["upload"], text="ساخت فایل به‌روزرسانی",
            command=self._export_update_file,
            bg=p["accent"], fg="#FFFFFF", padx=12, pady=6,
            font=(TOKENS["font_family"], 9, "bold"),
        ).pack(side="right")
        tk.Label(
            file_body,
            text=(
                "فایل به‌روزرسانی شامل نسخه جدید برنامه است و در اجرای "
                "بعدی خودکار جایگزین می‌شود."
            ),
            bg=p["card"], fg=p["muted"],
            font=(TOKENS["font_family"], 8), anchor="e",
        ).pack(fill="x", pady=(4, 0))
        self.update_pending_label = tk.Label(
            file_body, text="", bg=p["card"], fg=p["success"],
            font=(TOKENS["font_family"], 9, "bold"), anchor="e",
        )
        self.update_pending_label.pack(fill="x", pady=(4, 0))
        self._refresh_update_pending()
        notes_link = tk.Label(
            file_body, text="📋  تغییرات نسخه فعلی",
            bg=p["card"], fg=p["accent"], cursor="hand2",
            font=(TOKENS["font_family"], 8, "bold"), anchor="e",
        )
        notes_link.pack(fill="x", pady=(2, 0))
        notes_link.bind("<Button-1>", lambda _e: self._show_release_notes())

        # ==================== کارت تبادل اطلاعات ====================
        sync_body = self._make_card(body, "تبادل اطلاعات", "⇅")
        send_row = tk.Frame(sync_body, bg=p["card"])
        send_row.pack(fill="x", pady=(0, 9))

        # دکمه دریافت
        self.receive_button = AnimatedButton(
            send_row, ACTION_ICONS["download"], text="دریافت",
            command=lambda: self._sync_peer("receive"),
            bg=p["success"], fg="#FFFFFF", padx=12, pady=6,
            font=(TOKENS["font_family"], 9, "bold"),
        )
        self.receive_button.pack(side="right", padx=(6, 0))

        # دکمه ارسال
        self.send_button = AnimatedButton(
            send_row, ACTION_ICONS["refresh"], text="ارسال",
            command=lambda: self._sync_peer("send"),
            bg=p["accent"], fg="#FFFFFF", padx=12, pady=6,
            font=(TOKENS["font_family"], 9, "bold"),
        )
        self.send_button.pack(side="right")

        update_row = tk.Frame(sync_body, bg=p["card"])
        update_row.pack(fill="x", pady=(0, 9))
        self.update_button = AnimatedButton(
            update_row, ACTION_ICONS["download"],
            text="⬇  دریافت به‌روزرسانی از دستگاه جفت‌شده",
            command=self._fetch_peer_update,
            bg=p["warning"] if "warning" in p else p["accent"],
            fg="#FFFFFF", padx=12, pady=6,
            font=(TOKENS["font_family"], 9, "bold"),
        )
        self.update_button.pack(side="right")
        tk.Label(
            update_row,
            text="اگر نسخه دستگاه دیگر جدیدتر باشد، برنامه آن را دانلود و آماده می‌کند.",
            bg=p["card"], fg=p["muted"],
            font=(TOKENS["font_family"], 8), anchor="e",
        ).pack(side="right", padx=10)

        # توضیحات
        tk.Label(
            sync_body,
            text="پروژه‌ها، گزارش‌ها و ساعات کار بین دو دستگاه همگام می‌شوند.",
            bg=p["card"], fg=p["muted"],
            font=(TOKENS["font_family"], 9), anchor="e",
        ).pack(fill="x", pady=(0, 10))

        # ==================== کارت لاگ ====================
        log_frame = tk.Frame(
            sync_body, bg=p["border"], highlightthickness=1,
            highlightbackground=p["border"],
        )
        log_frame.pack(fill="both", expand=True)
        self.log_text = tk.Text(
            log_frame, height=6, wrap="word", state="disabled",
            bg=p["bg"], fg=p["text"], insertbackground=p["text"],
            selectbackground=p["accent"], relief="flat", padx=10, pady=8,
            font=(TOKENS["font_family"], 9),
        )
        log_scroll = ttk.Scrollbar(
            log_frame, orient="vertical", command=self.log_text.yview,
        )
        self.log_text.configure(yscrollcommand=log_scroll.set)
        self.log_text.pack(side="right", fill="both", expand=True)
        log_scroll.pack(side="left", fill="y")

    def _make_card(self, parent, title, icon):
        card = SurfaceCard(parent, self.palette, title=title, icon=icon)
        card.pack(fill="x", pady=(0, 12))
        return card.body

    def _tls_row(self, parent, title):
        p = self.palette
        box = tk.Frame(parent, bg=p["card"])
        box.pack(fill="x", pady=(0, 6))
        tk.Label(
            box, text=title, bg=p["card"], fg=p["muted"], anchor="e",
            font=(TOKENS["font_family"], 8, "bold"),
        ).pack(fill="x")
        value = tk.Label(
            box, text="—", bg=p["card"], fg=p["text"], anchor="e",
            justify="right", font=(TOKENS["font_family"], 8),
        )
        value.pack(fill="x")
        box.bind(
            "<Configure>",
            lambda event, lbl=value: lbl.configure(
                wraplength=max(200, event.width - 12)),
            add="+",
        )
        return value

    def _refresh_tls_status(self):
        p = self.palette
        cert = os.environ.get(lan_sync.TLS_CERT_ENV, "").strip()
        key = os.environ.get(lan_sync.TLS_KEY_ENV, "").strip()
        ca = os.environ.get(lan_sync.TLS_CA_ENV, "").strip()
        self.tls_cert_label.config(
            text=cert or "تنظیم نشده",
            fg=p.get("success", "#0f766e") if cert else p.get("danger", "#B42318"),
        )
        self.tls_key_label.config(
            text=key or "تنظیم نشده",
            fg=p.get("success", "#0f766e") if key else p.get("danger", "#B42318"),
        )
        if ca:
            self.tls_ca_label.config(
                text=ca,
                fg=p.get(
                    "success", "#0f766e"
                ) if os.path.isfile(ca) else p.get("danger", "#B42318"),
            )
        else:
            self.tls_ca_label.config(
                text="مخزن گواهی سیستمی (certifi)",
                fg=p["muted"],
            )

    def _choose_tls_file(self, env_name, title, log_text):
        if not self._can_manage():
            messagebox.showwarning(
                "مجوز لازم",
                "مجوز مدیریت همگام‌سازی را ندارید.",
                parent=self,
            )
            return
        path = filedialog.askopenfilename(
            parent=self,
            title=title,
            filetypes=[
                ("گواهی و کلید", "*.pem *.crt *.cer *.key"),
                ("همه فایل‌ها", "*.*"),
            ],
        )
        if not path:
            return
        os.environ[env_name] = path
        self._refresh_tls_status()
        self._log(f"{log_text}: {path}")
        if (os.environ.get(lan_sync.TLS_CERT_ENV, "").strip()
                and os.environ.get(lan_sync.TLS_KEY_ENV, "").strip()):
            self._restart_service()

    def _choose_cert(self):
        self._choose_tls_file(
            lan_sync.TLS_CERT_ENV, "انتخاب گواهی سرور (زنجیره PEM)",
            "گواهی TLS انتخاب شد",
        )

    def _choose_key(self):
        self._choose_tls_file(
            lan_sync.TLS_KEY_ENV, "انتخاب کلید خصوصی سرور",
            "کلید خصوصی TLS انتخاب شد",
        )

    def _choose_ca(self):
        self._choose_tls_file(
            lan_sync.TLS_CA_ENV, "انتخاب گواهی CA برای اعتماد",
            "مرجع اعتماد TLS انتخاب شد",
        )

    def _clear_ca(self):
        if not self._can_manage():
            messagebox.showwarning(
                "مجوز لازم",
                "مجوز مدیریت همگام‌سازی را ندارید.",
                parent=self,
            )
            return
        os.environ.pop(lan_sync.TLS_CA_ENV, None)
        self._refresh_tls_status()
        self._log("مرجع اعتماد سفارشی حذف شد؛ از مخزن گواهی سیستمی استفاده می‌شود.")

    def _restart_service(self):
        if self._destroyed:
            return
        if not self._can_manage():
            messagebox.showwarning(
                "مجوز لازم",
                "مجوز مدیریت همگام‌سازی را ندارید.",
                parent=self,
            )
            return
        self._log("در حال راه‌اندازی دوباره سرویس با تنظیمات TLS فعلی...")
        self._run_worker("restart", self._restart_worker)

    def _restart_worker(self):
        self._service.stop()
        return self._service.start()

    def _start_service(self):
        self._run_worker("service", self._service.start)

    def _generate_pin(self):
        self._run_worker("pin", self._service.rotate_pin)

    def _refresh_network(self):
        if self._destroyed:
            return
        self._log("در حال بازخوانی آدرس‌های شبکه...")
        self._run_worker("netinfo", self._service.refresh_network)

    def _scan_network(self):
        if self._scanning or self._destroyed:
            return
        self._scanning = True
        self.scan_button.config(state="disabled")
        self._log("در حال اسکن شبکه...")

        def scan():
            info = self._service.refresh_network()
            peers = self._service.discover_peers()
            return {"info": info, "peers": peers}

        self._run_worker("scan", scan)

    def _select_peer(self, _event=None):
        selection = self.peer_tree.selection()
        if not selection:
            return
        self._selected_peer_id = selection[0]
        peer = self._peers.get(self._selected_peer_id)
        if peer:
            self.connection_status.config(
                text=f"انتخاب‌شده: {peer['hostname']}  ({peer['ip']})",
                fg=self.palette["text"],
            )

    # ==================== تبادل اطلاعات با فایل ====================

    def _export_data_file(self):
        from electrocalc.auth import security
        try:
            security.require("backup.create")
        except Exception:
            messagebox.showwarning(
                "مجوز لازم", "مجوز ساخت پشتیبان را ندارید.", parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self, title="محل ذخیره فایل اطلاعات",
            defaultextension=".ecdata",
            initialfile="electrocalc_data.ecdata",
            filetypes=[("فایل اطلاعات ElectroCalc", "*.ecdata"),
                       ("همه فایل‌ها", "*.*")],
        )
        if not path:
            return
        passphrase = simpledialog.askstring(
            "گذرواژه فایل",
            "یک گذرواژه برای رمزنگاری فایل اطلاعات انتخاب کنید\n"
            "(حداقل ۶ کاراکتر — آن را جداگانه به دریافت‌کننده بدهید):",
            show="*", parent=self)
        if not passphrase:
            return
        confirm = simpledialog.askstring(
            "تأیید گذرواژه", "گذرواژه را دوباره وارد کنید:",
            show="*", parent=self)
        if confirm != passphrase:
            messagebox.showerror("خطا", "گذرواژه‌ها یکسان نیستند.",
                                 parent=self)
            return
        try:
            from electrocalc.core import data_transfer
            data_transfer.export_data(path, passphrase)
        except Exception as exc:
            messagebox.showerror("ساخت فایل اطلاعات", str(exc), parent=self)
            return
        messagebox.showinfo(
            "ساخت فایل اطلاعات",
            f"فایل اطلاعات ساخته شد:\n{path}\n\n"
            "این فایل را برای کاربر بفرستید و گذرواژه فایل را جداگانه "
            "اطلاع دهید.",
            parent=self)

    def _import_data_file(self):
        from electrocalc.auth import security
        try:
            security.require("backup.restore")
        except Exception:
            messagebox.showwarning(
                "مجوز لازم", "مجوز بازیابی پشتیبان را ندارید.", parent=self)
            return
        path = filedialog.askopenfilename(
            parent=self, title="انتخاب فایل اطلاعات",
            filetypes=[("فایل اطلاعات ElectroCalc", "*.ecdata"),
                       ("همه فایل‌ها", "*.*")],
        )
        if not path:
            return
        passphrase = simpledialog.askstring(
            "گذرواژه فایل",
            "گذرواژه‌ای که فرستنده برای فایل تعیین کرده را وارد کنید:",
            show="*", parent=self)
        if not passphrase:
            return
        if not messagebox.askyesno(
                "هشدار جایگزینی",
                "تمام اطلاعات فعلی این دستگاه با اطلاعات داخل فایل "
                "جایگزین می‌شود.\n\n"
                "اطلاعات فقط پس از بسته و باز شدن دوباره برنامه اعمال "
                "می‌شود.\n\nادامه می‌دهید؟",
                parent=self):
            return
        try:
            from electrocalc.core import data_transfer
            data_transfer.import_data(path, passphrase)
        except Exception as exc:
            messagebox.showerror("ورود فایل اطلاعات", str(exc), parent=self)
            return
        messagebox.showinfo(
            "ورود فایل اطلاعات",
            "فایل اطلاعات دریافت شد.\n\n"
            "برای اعمال، برنامه را کاملاً ببندید و دوباره اجرا کنید.",
            parent=self)

    # ==================== به‌روزرسانی برنامه ====================

    def _refresh_update_pending(self):
        try:
            from electrocalc.core import updater
            if updater.has_pending_update():
                pending = updater._read_pending() or {}
                version = pending.get("version", "؟")
                self.update_pending_label.config(
                    text=(f"✅ به‌روزرسانی به نسخه {version} آماده است — "
                          "با بستن و باز کردن دوباره برنامه اعمال می‌شود."))
                return
        except Exception:
            pass
        self.update_pending_label.config(text="")

    def _show_release_notes(self):
        from electrocalc.config import release_notes
        win = tk.Toplevel(self)
        win.title(f"تغییرات نسخه {C.APP_VERSION}")
        win.transient(self.winfo_toplevel())
        win.grab_set()
        p = self.palette
        tk.Label(
            win, text=release_notes.format_notes(C.APP_VERSION),
            bg=p["card"], fg=p["text"], justify="right", anchor="e",
            font=(TOKENS["font_family"], 10), padx=18, pady=16,
        ).pack(fill="both", expand=True)
        tk.Button(
            win, text="بستن", command=win.destroy,
            bg=p["accent"], fg="#FFFFFF", relief="flat", bd=0,
            cursor="hand2", font=(TOKENS["font_family"], 9, "bold"),
            padx=18, pady=6,
        ).pack(pady=(0, 14))
        win.update_idletasks()
        w = min(520, win.winfo_screenwidth() - 80)
        h = min(420, win.winfo_screenheight() - 80)
        win.geometry(f"{w}x{h}")

    def _export_update_file(self):
        try:
            from electrocalc.auth import security
            security.require("sync.manage")
        except Exception:
            messagebox.showwarning(
                "مجوز لازم", "مجوز مدیریت همگام‌سازی را ندارید.",
                parent=self)
            return
        from tkinter import filedialog
        import shutil
        try:
            from electrocalc.core import updater
            built = updater.build_update_package()
        except Exception as exc:
            messagebox.showerror("ساخت فایل به‌روزرسانی", str(exc),
                                 parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self, title="محل ذخیره فایل به‌روزرسانی",
            defaultextension=".zip",
            initialfile=f"ElectroCalc-update-{C.APP_VERSION}.zip",
            filetypes=[("بسته به‌روزرسانی", "*.zip"),
                       ("همه فایل‌ها", "*.*")],
        )
        if not path:
            return
        try:
            shutil.copy2(built, path)
        except OSError as exc:
            messagebox.showerror("خطا", str(exc), parent=self)
            return
        messagebox.showinfo(
            "ساخت فایل به‌روزرسانی",
            f"فایل به‌روزرسانی نسخه {C.APP_VERSION} ساخته شد:\n{path}\n\n"
            "این فایل را برای دستگاه دیگر بفرستید؛ آن‌ها از کارت «تبادل "
            "اطلاعات با فایل» گزینه «ورود فایل به‌روزرسانی» را می‌زنند.",
            parent=self)

    def _import_update_file(self):
        try:
            from electrocalc.auth import security
            security.require("sync.manage")
        except Exception:
            messagebox.showwarning(
                "مجوز لازم", "مجوز مدیریت همگام‌سازی را ندارید.",
                parent=self)
            return
        path = filedialog.askopenfilename(
            parent=self, title="انتخاب فایل به‌روزرسانی",
            filetypes=[("بسته به‌روزرسانی", "*.zip"),
                       ("همه فایل‌ها", "*.*")],
        )
        if not path:
            return
        try:
            from electrocalc.core import updater
            pending = updater.stage_update_package(path)
        except Exception as exc:
            messagebox.showerror("ورود فایل به‌روزرسانی", str(exc),
                                 parent=self)
            return
        notes = str(pending.get("notes") or "").strip()
        detail = (
            f"به‌روزرسانی به نسخه {pending['version']} آماده شد.\n\n"
            "برای اعمال، برنامه را ببندید و دوباره اجرا کنید."
        )
        if notes:
            detail += f"\n\nتغییرات این نسخه:\n{notes}"
        messagebox.showinfo("ورود فایل به‌روزرسانی", detail, parent=self)
        self._refresh_update_pending()

    def _fetch_peer_update(self):
        peer = self._paired_peer
        if peer is None:
            messagebox.showwarning(
                "دستگاه انتخاب نشده",
                "ابتدا با PIN به دستگاه موردنظر جفت‌سازی کنید.",
                parent=self)
            return
        peer_version = str(peer.get("version") or "")
        if peer_version:
            from electrocalc.core import updater
            if not updater._is_newer(peer_version, C.APP_VERSION):
                messagebox.showinfo(
                    "به‌روزرسانی",
                    f"نسخه دستگاه دیگر ({peer_version}) جدیدتر از نسخه "
                    f"فعلی ({C.APP_VERSION}) نیست.",
                    parent=self)
                return
        if not self._pair_token:
            messagebox.showwarning(
                "اتصال لازم", "ابتدا با PIN جفت‌سازی کنید.", parent=self)
            return
        self._run_worker(
            "update_fetch",
            lambda: self._service.fetch_update_from_peer(
                peer, self._pair_token),
        )

    # ==================== مدیریت دسترسی ====================

    def _can_manage(self):
        try:
            from electrocalc.auth import security
            return security.has("sync.manage")
        except Exception:
            return False

    def _connect_peer(self):
        if not self._can_manage():
            messagebox.showwarning(
                "مجوز لازم",
                "مجوز مدیریت همگام‌سازی را ندارید.",
                parent=self,
            )
            return
        peer = self._peers.get(self._selected_peer_id)
        pin = self.peer_pin_var.get().strip()
        if peer is None:
            messagebox.showwarning(
                "انتخاب دستگاه", "ابتدا یک دستگاه را انتخاب کنید.", parent=self,
            )
            return
        if len(pin) != 6 or not pin.isdigit():
            messagebox.showwarning(
                "PIN نامعتبر", "PIN باید یک کد ۶ رقمی باشد.", parent=self,
            )
            return
        self._paired_peer = None
        self._pair_token = None
        self.connect_button.config(state="disabled")
        self._log(f"در حال جفت‌سازی با PIN: {peer['ip']}...")
        self._run_worker(
            "connect",
            lambda: self._service.pair_with_peer(peer, pin),
            peer,
        )

    def _sync_peer(self, direction="send"):
        if self._busy:
            return
        if not self._can_manage():
            messagebox.showwarning(
                "مجوز لازم",
                "مجوز مدیریت همگام‌سازی را ندارید.",
                parent=self,
            )
            return
        if not self._paired_peer or not self._pair_token:
            messagebox.showwarning(
                "اتصال با PIN",
                "ابتدا به یک دستگاه متصل شوید.",
                parent=self,
            )
            return
        self._busy = True
        self._log(
            "در حال ارسال اطلاعات..." if direction == "send"
            else "در حال دریافت اطلاعات..."
        )

        username = ""
        try:
            if self.app.current_user:
                username = self.app.current_user.get("username", "") or ""
        except (AttributeError, TypeError):
            pass
        self._run_worker(
            "sync",
            lambda: self._service.sync_with_peer(
                self._paired_peer, self._pair_token, username=username,
            ),
            direction,
        )

    def _run_worker(self, event_name, function, *result_args):
        def worker():
            try:
                from electrocalc.auth import security
                security.set_actor(getattr(self.app, "current_user", None))
                try:
                    result = function()
                finally:
                    security.clear_actor()
                self._events.put((event_name, True, result, result_args))
            except Exception as exc:
                self._events.put((event_name, False, str(exc), result_args))

        threading.Thread(target=worker, daemon=True).start()

    def _poll_events(self):
        if self._destroyed:
            return
        try:
            while True:
                name, ok, result, args = self._events.get_nowait()
                if name in ("service", "restart"):
                    if ok:
                        self._show_local_info(result)
                        self._log("سرویس همگام‌سازی آماده است.")
                    else:
                        self._refresh_tls_status()
                        self._log(f"راه‌اندازی سرویس ناموفق بود: {result}")
                        messagebox.showerror(
                            "خطای سرویس",
                            "راه‌اندازی سرویس LAN ممکن نشد:\n"
                            f"{result}\n\n"
                            "در کارت «امنیت ارتباط» گواهی سرور و کلید خصوصی "
                            "را تنظیم کنید و سپس سرویس را دوباره راه‌اندازی "
                            "کنید.",
                            parent=self,
                        )
                elif name == "pin":
                    if ok:
                        self._show_local_info(result)
                        self._log(
                            "PIN جدید تولید شد. برای اتصال، آن را در اختیار "
                            "دستگاه مقابل بگذارید."
                        )
                    else:
                        self._show_error("تولید PIN", result)
                elif name == "netinfo":
                    if ok:
                        self._show_local_info(result)
                        count = len(result.get("ips") or [])
                        self._log(
                            f"آدرس‌های شبکه بازخوانی شد؛ {count} آدرس IPv4 فعال."
                        )
                    else:
                        self._show_error("بازخوانی شبکه", result)
                elif name == "scan":
                    self._scanning = False
                    self.scan_button.config(state="normal")
                    if ok:
                        if isinstance(result, dict):
                            self._show_local_info(result.get("info", {}))
                            self._display_peers(result.get("peers", []))
                        else:
                            self._display_peers(result)
                    else:
                        self._log(f"اسکن شبکه ناموفق بود: {result}")
                        self._show_error("خطای اسکن", result)
                elif name == "connect":
                    self.connect_button.config(state="normal")
                    peer = args[0]
                    if ok:
                        self._paired_peer = peer
                        self._pair_token = result["token"]
                        self.connection_status.config(
                            text=(
                                f"جفت‌سازی انجام شد: {peer['hostname']} "
                                f"({peer['ip']})"
                            ),
                            fg=self.palette["success"],
                        )
                        self.peer_pin_var.set("")
                        self._log(f"جفت‌سازی با {peer['ip']} انجام شد.")
                    else:
                        self._paired_peer = None
                        self._pair_token = None
                        self._log(f"اتصال برقرار نشد: {result}")
                        messagebox.showerror("اتصال ناموفق", result, parent=self)
                elif name == "update_fetch":
                    if ok:
                        self._log(
                            "بسته به‌روزرسانی از دستگاه دریافت و آماده شد؛ "
                            "در اجرای بعدی اعمال می‌شود."
                        )
                        notes = str(result.get("notes") or "").strip()
                        detail = (
                            f"به‌روزرسانی به نسخه "
                            f"{result.get('version', 'جدید')} آماده شد.\n\n"
                            "برنامه را ببندید و دوباره اجرا کنید."
                        )
                        if notes:
                            detail += f"\n\nتغییرات این نسخه:\n{notes}"
                        messagebox.showinfo("به‌روزرسانی", detail,
                                            parent=self)
                        self._refresh_update_pending()
                    else:
                        self._log(f"دریافت به‌روزرسانی ناموفق بود: {result}")
                        messagebox.showerror(
                            "خطای به‌روزرسانی", result, parent=self)
                elif name == "sync":
                    self._busy = False
                    direction = args[0] if args else "send"
                    if ok:
                        self._log(
                            f"{'ارسال' if direction == 'send' else 'دریافت'} "
                            f"کامل شد. دریافت: {result['received']}، "
                            f"ارسال: {result['sent']} رکورد."
                        )
                    else:
                        self._log(f"تبادل اطلاعات ناموفق بود: {result}")
                        messagebox.showerror("خطای همگام‌سازی", result, parent=self)
        except queue.Empty:
            pass
        if self._destroyed:
            return
        try:
            self._poll_job = self.after(100, self._poll_events)
        except tk.TclError:
            self._poll_job = None

    def _show_local_info(self, info):
        if self._destroyed or not info:
            return
        self.device_label.config(
            text=f"شناسه دستگاه: {info.get('device_id', '—')}"
        )
        interfaces = info.get("interfaces") or []
        lines = []
        for item in interfaces:
            ip = item.get("ip") if isinstance(item, dict) else None
            if not ip:
                continue
            name = item.get("name") if isinstance(item, dict) else ""
            lines.append(f"•  {ip}" + (f"   ({name})" if name else ""))
        if not lines:
            ips = info.get("ips") or [info.get("ip")]
            lines = [f"•  {ip}" for ip in ips if ip]
        self.ip_label.config(text="\n".join(lines) if lines else "IPهای محلی: —")
        self.port_label.config(text=f"درگاه: {info.get('port', '—')}")
        self.pin_label.config(text=info.get("pin", "------"))

    def _display_peers(self, peers):
        if self._destroyed:
            return
        self._peers = {peer["device_id"]: peer for peer in peers}
        self._selected_peer_id = None
        for item in self.peer_tree.get_children():
            self.peer_tree.delete(item)
        for peer in peers:
            self.peer_tree.insert(
                "", "end", iid=peer["device_id"],
                values=(peer["ip"], peer["hostname"], peer["device_id"],
                        peer.get("version") or "—"),
            )
        if peers:
            self._log(f"دستگاه پیدا شد: {len(peers)} دستگاه در شبکه موجود است.")
        else:
            self._log("دستگاهی پیدا نشد. بررسی کنید هر دو دستگاه به یک شبکه متصل باشند.")

    def _show_error(self, title, detail):
        messagebox.showerror(title, detail, parent=self)

    def _log(self, message):
        if self._destroyed:
            return
        try:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", f"{message}\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        except tk.TclError:
            pass

    def destroy(self):
        self._destroyed = True
        if self._poll_job is not None:
            try:
                self.after_cancel(self._poll_job)
            except tk.TclError:
                pass
            self._poll_job = None
        for button in (getattr(self, "send_button", None),
                       getattr(self, "receive_button", None)):
            if button is not None:
                try:
                    button.stop()
                except tk.TclError:
                    pass
        try:
            self._service.stop()
        except Exception:
            pass
        try:
            super().destroy()
        except tk.TclError:
            pass