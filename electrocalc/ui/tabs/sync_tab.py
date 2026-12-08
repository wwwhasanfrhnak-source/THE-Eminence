"""PIN-authenticated LAN synchronization interface (light theme)."""

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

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
            local_row, text="درگاه: —", bg=p["card"], fg=p["muted"],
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
            discovery_top, text="IP  ·  نام دستگاه  ·  شناسه",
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
            columns=("ip", "hostname", "device_id"),
            show="headings",
            height=5,
            selectmode="browse",
            style="LanSync.Treeview",
        )
        self.peer_tree.heading("ip", text="IP")
        self.peer_tree.heading("hostname", text="نام دستگاه")
        self.peer_tree.heading("device_id", text="شناسه دستگاه")
        self.peer_tree.column("ip", width=140, anchor="center")
        self.peer_tree.column("hostname", width=190, anchor="center")
        self.peer_tree.column("device_id", width=260, anchor="center")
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
                values=(peer["ip"], peer["hostname"], peer["device_id"]),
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