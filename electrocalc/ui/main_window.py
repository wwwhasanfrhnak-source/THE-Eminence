"""پنجره اصلی THE Eminence — با خروجی PDF/Excel."""

import os
import queue
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from typing import Optional
import traceback
from datetime import datetime
from tkinter import ttk, messagebox
from pathlib import Path
from PIL import Image, ImageTk, ImageSequence

import customtkinter as ctk

from electrocalc.ui.font_system import mono
from electrocalc.ui.font_system import fa, mono
from electrocalc.config import constants as C
from electrocalc.config import themes as themes_module
from electrocalc.ui.ctk_ui import (
    CARD_RADIUS, CONTROL_RADIUS, configure_appearance, ui_font,
)
from electrocalc.ui.zoom import TkZoomController
from electrocalc.core import timer as timer_module
from electrocalc.core.background_processor import BackgroundProcessor
from electrocalc.data.database import close_all_connections
from electrocalc.ui.design_system import (
    apply_ttk_styles, apply_zoom_metrics, cancel_all_after, fit_dialog,
    install_safe_after, pill_button, window_frame, work_area,
)
from electrocalc.ui.labels import project_status_fa
from electrocalc.ui.scrollable_frame import (
    get_scroll_mode, get_scroll_speed, _current_speed,
)
from electrocalc.utils.logger import log
from electrocalc.utils.paths import get_asset_path


def _hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def _rgb_hex(r, g, b):
    return f"#{r:02x}{g:02x}{b:02x}"


def _fmt_elapsed(seconds):
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def draw_h_gradient(canvas, x1, y1, x2, y2, c1, c2):
    r1, g1, b1 = _hex_rgb(c1)
    r2, g2, b2 = _hex_rgb(c2)
    steps = max(1, x2 - x1)
    for i in range(steps):
        r = r1 + (r2 - r1) * i // steps
        g = g1 + (g2 - g1) * i // steps
        b = b1 + (b2 - b1) * i // steps
        canvas.create_line(x1 + i, y1, x1 + i, y2, fill=_rgb_hex(r, g, b))


class TouchScrollable:
    def __init__(self):
        self._drag_data = {"y": 0, "x": 0, "scrolling": False}

    def enable_touch_scroll(self, widget, canvas):
        widget.bind("<Button-1>", lambda e: self._on_start(e), add="+")
        widget.bind("<B1-Motion>", lambda e: self._on_move(e, canvas), add="+")
        widget.bind("<ButtonRelease-1>", lambda e: self._on_end(e), add="+")

    def _on_start(self, event):
        self._drag_data["x"] = event.x_root
        self._drag_data["y"] = event.y_root
        self._drag_data["scrolling"] = False

    def _on_move(self, event, canvas):
        if self._drag_data["y"] == 0:
            return
        dy = event.y_root - self._drag_data["y"]
        dx = event.x_root - self._drag_data["x"]
        if abs(dx) > abs(dy) and not self._drag_data["scrolling"]:
            return
        if not self._drag_data["scrolling"]:
            if abs(dy) < 5:
                return
            self._drag_data["scrolling"] = True
        try:
            step = int(-1 * dy * _current_speed * 0.5)
            if step == 0:
                return
            canvas.yview_scroll(step, "units")
        except Exception:
            pass
        self._drag_data["y"] = event.y_root
        self._drag_data["x"] = event.x_root

    def _on_end(self, event):
        self._drag_data["scrolling"] = False


class SidebarButton(ctk.CTkFrame):
    """آیتم منوی کناری با گوشه‌های گرد و حالت فعال آبی روشن."""

    def __init__(self, parent, icon, text, command, palette, collapsed=False,
                 pinned=False, on_pin_toggle=None, on_context_menu=None):
        super().__init__(
            parent,
            fg_color="transparent",
            corner_radius=12,
            height=42,
            cursor="hand2",
        )
        self.pack_propagate(False)
        self.palette = palette
        self.command = command
        self.active = False
        self.collapsed = collapsed
        self.icon = icon
        self.text = text
        self.pinned = pinned
        self.on_pin_toggle = on_pin_toggle
        self.on_context_menu = on_context_menu
        family = palette.get("font_family", "Vazirmatn")

        self.indicator = ctk.CTkFrame(
            self, width=4, corner_radius=2, fg_color="transparent"
        )
        self.indicator.pack(side="right", fill="y", padx=(5, 0), pady=11)

        self.icon_label = ctk.CTkLabel(
            self,
            text=icon,
            width=24,
            font=ui_font(C.FONT_FAMILY, 15, "regular"),
            text_color=palette["muted"],
        )
        self.icon_label.pack(side="right", padx=(8, 8 if not collapsed else 0))

        self.label = ctk.CTkLabel(
            self,
            text=text,
            anchor="e",
            font=ui_font(C.FONT_FAMILY, 10, "semibold"),
            text_color=palette["muted"],
        )
        if not collapsed:
            self.label.pack(side="right", fill="x", expand=True, padx=(0, 2))

        self.pin_btn = None
        if not collapsed:
            self.pin_btn = ctk.CTkLabel(
                self, text="📌", width=18,
                font=ui_font(C.FONT_FAMILY, 11, "regular"),
                text_color=palette["accent"] if pinned else palette["muted"],
                cursor="hand2",
            )
            self.pin_btn.pack(side="left", padx=(0, 8))

        self._press_pos = (0, 0)
        targets = [self, self.icon_label] + ([] if collapsed else [self.label])
        for widget in targets:
            widget.bind("<Enter>", self._enter)
            widget.bind("<Leave>", self._leave)
            widget.bind("<ButtonPress-1>", self._on_press, add="+")
            widget.bind("<ButtonRelease-1>", self._click_release)
            widget.bind("<Button-3>", self._on_context_menu)
        if self.pin_btn is not None:
            self.pin_btn.bind("<Button-1>", self._toggle_pin_click)
            self.pin_btn.bind("<Button-3>", self._on_context_menu)

    def _toggle_pin_click(self, _event=None):
        if self.on_pin_toggle:
            self.on_pin_toggle()

    def _on_context_menu(self, event):
        if self.on_context_menu:
            self.on_context_menu(event)

    def set_pinned(self, pinned):
        self.pinned = pinned
        if self.pin_btn is not None:
            self.pin_btn.configure(
                text_color=self.palette["accent"] if pinned
                else self.palette["muted"])

    def _refresh_pin_color(self):
        if self.pin_btn is not None:
            self.pin_btn.configure(
                text_color=self.palette["accent"] if self.pinned
                else self.palette["muted"])

    def _on_press(self, event):
        self._press_pos = (event.x_root, event.y_root)

    def _click_release(self, event):
        dx = abs(event.x_root - self._press_pos[0])
        dy = abs(event.y_root - self._press_pos[1])
        if dx < 6 and dy < 6:
            self.command()

    def _enter(self, _event=None):
        if not self.active:
            self.configure(fg_color=self.palette["active_bg"])
            self.label.configure(text_color=self.palette["text"])
            self.icon_label.configure(text_color=self.palette["accent"])

    def _leave(self, _event=None):
        if not self.active:
            self.configure(fg_color="transparent")
            self.label.configure(text_color=self.palette["muted"])
            self.icon_label.configure(text_color=self.palette["muted"])

    def set_active(self, active):
        self.active = active
        self.configure(
            fg_color=self.palette["active_bg"] if active else "transparent"
        )
        self.indicator.configure(
            fg_color=self.palette["accent"] if active else "transparent"
        )
        self.icon_label.configure(
            text_color=self.palette["accent"] if active else self.palette["muted"]
        )
        self.label.configure(
            text_color=self.palette["text"] if active else self.palette["muted"]
        )


class MainWindow(TouchScrollable):
    def __init__(self, current_user=None):
        install_safe_after()
        TouchScrollable.__init__(self)

        self.current_user = dict(current_user) if current_user is not None else None
        try:
            from electrocalc.auth import security as security_module
            security_module.set_actor(self.current_user)
        except Exception:
            pass
        self.scroll_mode = get_scroll_mode()
        self.scroll_speed = get_scroll_speed()

        self.pages = []
        self.sidebar_buttons = []
        self._tab_classes = {}
        self._built = []
        self.current_page = -1

        self._avatar_ref = None
        self._check_job = None
        self._timer_job = None
        self._lock_job = None
        self._notif_job = None
        self._last_activity = time.monotonic()
        self._lock_after = 0
        self.locked_out = False
        self._session_id = None
        self._session_seconds = 0
        self._session_started_at = None
        self._current_project_id = None
        self._sidebar_collapsed = False
        self._sidebar_frame = None
        self._content_frame = None
        self._pinned_tabs = self._load_pinned_tabs()
        self._sidebar_item_modules = []
        self._bell_label = None
        self._bell_badge = None
        self._page_title_label = None
        self._page_subtitle_label = None
        self._zoom_percent_label = None

        self._toggle_sidebar_btn = None
        self._change_btn = None
        self._proj_label = None
        self._timer_label = None
        self.status_var = None

        self._menu_img = None
        self._search_img = None
        self._news_icon = None

        self._closing = False
        self._shutdown_done = False
        self._update_job = None
        self._update_check_job = None
        self._update_queue = queue.Queue()
        self._update_info = None
        self._update_dialog = None
        self._update_progress_win = None
        self._update_progress_bar = None
        self._update_progress_label = None
        self._update_cancel = threading.Event()
        self._update_check_running = False
        self._update_downloading = False
        self._update_notified_version = None
        self._auto_lock_bindings = []

        # لایه پردازش پس‌زمینه (Proセッサ پس‌زمینه)
        self.bg_processor = BackgroundProcessor()
        self.bg_processor.start()
        self._bg_flush_job: Optional[str] = None

        try:
            from electrocalc.core import settings as st
            self.current_theme = st.get_setting("app_theme", "light")
        except Exception:
            self.current_theme = "light"

        if self.current_theme not in themes_module.get_names():
            self.current_theme = "light"

        themes_module.apply_to_constants(self.current_theme)
        self.palette = themes_module.get_palette(self.current_theme)

        configure_appearance(self.palette["bg"])
        self.root = tk.Tk()
        # فعال‌سازی flush دوره‌ای نتایج پس‌زمینه (هر ۱۰۰ms)
        self._bg_flush_job = self.root.after(100, self._flush_bg_callbacks)
        username = (self.current_user or {}).get("username", "")
        from electrocalc.core import settings as st
        initial_zoom = st.get_user_zoom(username) if username else 1.0
        self.zoom_controller = TkZoomController(
            self.root,
            username,
            initial=initial_zoom,
            on_change=self._update_zoom_display,
            on_input=self._mark_activity,
        )
        self._configure_fonts()
        self._setup_root()
        self._maybe_backup_on_start()
        self._build_all()
        self._start_active_check()
        self._setup_auto_lock()

        if self._has_timer_permission():
            self._start_session_timer()

        self._start_notification_check()
        self._start_update_check()
        self.root.bind("<Control-k>", lambda e: self._show_search())

        log.info(f"MainWindow ساخته شد. تم: {self.current_theme}")

    def run(self):
        """اجرای پنجره اصلی و پاک‌سازی تضمینی بعد از بسته شدن."""
        try:
            self.root.mainloop()
        finally:
            if not self._shutdown_done:
                self._shutdown()
        return self.locked_out

    def _configure_fonts(self):
        from electrocalc.ui.font_system import (
            FONT_EN, FONT_MONO, apply_tk_defaults, refresh_families,
        )

        refresh_families(self.root)
        families = {name.casefold(): name for name in tkfont.families(self.root)}
        default_family = tkfont.nametofont(
            "TkDefaultFont", root=self.root
        ).actual("family")
        self.font_family = next(
            (
                families[name.casefold()]
                for name in (
                    "Vazirmatn",
                    "IRANSans",
                    "Noto Sans Arabic",
                    "Tahoma",
                    "DejaVu Sans",
                    "Arial",
                )
                if name.casefold() in families
            ),
            default_family,
        )
        self.font_brand = FONT_EN
        self.font_mono = FONT_MONO
        self.palette["font_family"] = self.font_family
        self.palette["font_brand"] = self.font_brand
        self.palette["font_mono"] = self.font_mono

        # همهٔ فونت‌های پیش‌فرض Tk روی وزیرمتن و فونت ثابت روی JetBrains Mono.
        apply_tk_defaults(self.root)

    def _has_timer_permission(self):
        if not self.current_user:
            return False
        from electrocalc.auth import permissions as perms_module
        if perms_module.is_superadmin(self.current_user):
            return False
        return perms_module.has_permission(self.current_user, "timer.use")

    def _can(self, permission):
        if not self.current_user:
            return False
        from electrocalc.auth import permissions as perms_module
        return perms_module.has_permission(self.current_user, permission)

    def _maybe_backup_on_start(self):
        """پشتیبان خودکار روزانه در صورت فعال بودن تنظیم."""
        try:
            from electrocalc.core import settings as st
            if st.get_setting("backup_on_start", "0") != "1":
                return
            from electrocalc.core import backup as backup_module
            today = datetime.now().date().isoformat()
            if any(str(b.get("created_at", "")).startswith(today)
                   for b in backup_module.list_backups()):
                return
            backup_module.create_backup("پشتیبان خودکار در شروع برنامه")
            log.info("پشتیبان خودکار روزانه ساخته شد.")
        except Exception as e:
            log.error(f"خطا در پشتیبان خودکار: {e}")

    def _flush_bg_callbacks(self) -> None:
        """Netایج پس‌زمینه را در main thread اعمال می‌کند (دوره‌ای)."""
        try:
            if not self._closing and self.root.winfo_exists():
                self.bg_processor.flush_callbacks(self.root)
        except Exception:
            pass
        # برنامه‌ریزی برای فریم بعدی
        if not self._closing:
            try:
                self._bg_flush_job = self.root.after(100, self._flush_bg_callbacks)
            except Exception:
                self._bg_flush_job = None

    def _cancel_job(self, attr):
        job = getattr(self, attr, None)
        if job is None:
            return
        try:
            self.root.after_cancel(job)
        except Exception:
            pass
        setattr(self, attr, None)

    def _setup_auto_lock(self):
        """قفل خودکار پس از بی‌فعالیتی (بازگشت به صفحه ورود)."""
        try:
            from electrocalc.core import settings as st
            minutes = int(float(st.get_setting("auto_lock_minutes", "0") or 0))
        except Exception:
            return
        if minutes <= 0:
            return

        self._lock_after = minutes * 60
        for sequence in ("<Any-KeyPress>", "<Any-ButtonPress>", "<MouseWheel>"):
            try:
                self.root.bind_all(sequence, self._mark_activity, add="+")
                self._auto_lock_bindings.append(sequence)
            except Exception:
                pass
        self._lock_job = self.root.after(15000, self._auto_lock_check)

    def _mark_activity(self, _event=None):
        if not self._closing:
            self._last_activity = time.monotonic()

    def _auto_lock_check(self):
        self._lock_job = None
        if self.locked_out or self._closing:
            return
        try:
            if not self.root.winfo_exists():
                return
        except Exception:
            return
        if time.monotonic() - self._last_activity >= self._lock_after:
            self._lock_now()
            return
        self._lock_job = self.root.after(15000, self._auto_lock_check)

    def _lock_now(self):
        if self._closing:
            return
        self._closing = True
        self.locked_out = True
        self._cancel_job("_lock_job")
        if self.current_user:
            try:
                from electrocalc.core import audit as audit_module
                audit_module.log_action(
                    username=self.current_user["username"],
                    action="auto_lock",
                    description="قفل خودکار به دلیل بی‌فعالیتی",
                )
            except Exception:
                pass
            token = self.current_user.get("session_token")
            if token:
                try:
                    from electrocalc.auth import sessions as sessions_module
                    sessions_module.logout(
                        token, self.current_user.get("username"),
                        platform="windows",
                    )
                except Exception:
                    pass
        if self._session_id:
            self._end_session()
        try:
            messagebox.showinfo(
                "قفل خودکار",
                "به دلیل عدم فعالیت، برنامه قفل شد.\n"
                "برای ادامه دوباره وارد شوید.",
            )
        except Exception:
            pass
        self._shutdown()

    def _setup_root(self):
        self.root.title(C.APP_TITLE)
        self.root.update_idletasks()
        avail_w, avail_h = work_area(self.root)
        frame_w, frame_h = window_frame(self.root)
        w = min(1200, avail_w - frame_w)
        h = min(760, avail_h - frame_h)
        self.root.minsize(min(1100, w), min(700, h))
        self.root.configure(bg=self.palette["bg"])
        x = max(0, (avail_w - w - frame_w) // 2)
        y = max(0, (avail_h - h - frame_h) // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.report_callback_exception = self._report_callback_exception

        try:
            icon_path = Path(get_asset_path("icon.ico"))
            if icon_path.exists():
                self.root.iconbitmap(str(icon_path))
        except Exception:
            pass

    def _report_callback_exception(self, exc, value, tb):
        """نمایش خطاهای مجوز در لایه منطق به‌جای traceback خام."""
        if isinstance(value, PermissionError):
            log.warning(f"عملیات بدون مجوز مسدود شد: {value}")
            try:
                messagebox.showerror(
                    "عدم دسترسی", str(value), parent=self.root,
                )
            except Exception:
                pass
            return
        log.error("خطای رابط کاربری:\n" + "".join(
            traceback.format_exception(exc, value, tb)
        ))
        try:
            messagebox.showerror(
                "خطا", str(value), parent=self.root,
            )
        except Exception:
            pass

    def _load_header_image(self, filename, size):
        """تصویر هدر را از assets می‌خواند؛ None اگر فایل نبود/خراب بود."""
        try:
            path = Path(get_asset_path(filename))
            if not path.exists():
                return None
            img = Image.open(path)
            if getattr(img, "n_frames", 1) > 1:
                img.seek(0)
            img = img.convert("RGBA")
            if (path.suffix.lower() == ".gif"
                    and img.getchannel("A").getextrema() == (255, 255)):
                # GIFهای هدر پس‌زمینه‌ی نزدیک‌سفید را داخل فایل ذخیره
                # کرده‌اند؛ فقط هنگام نمایش شفاف می‌شود تا در تم تیره
                # مربع روشن دیده نشود (فایل و اندازه دست‌نخورده).
                pixels = img.load()
                for y in range(img.height):
                    for x in range(img.width):
                        r, g, b, _a = pixels[x, y]
                        if min(r, g, b) >= 242:
                            pixels[x, y] = (r, g, b, 0)
            return ctk.CTkImage(light_image=img, dark_image=img, size=size)
        except Exception:
            return None

    def _setup_ttk_styles(self):
        style = ttk.Style(self.root)
        apply_ttk_styles(style, self.palette, self.font_family)
        if self.scroll_mode == "touch":
            style.configure("Touch.Vertical.TScrollbar", width=28, arrowsize=22)
            style.configure("Vertical.TScrollbar", width=28, arrowsize=22)
        else:
            style.configure("Vertical.TScrollbar", width=10, arrowsize=9)
        try:
            self.root.option_add("*TCombobox*Listbox.background",
                                 self.palette["card"])
            self.root.option_add("*TCombobox*Listbox.foreground",
                                 self.palette["text"])
            self.root.option_add("*TCombobox*Listbox.selectBackground",
                                 self.palette["accent"])
            self.root.option_add("*TCombobox*Listbox.selectForeground",
                                 self.palette.get("accent_contrast", "#FFFFFF"))
        except tk.TclError:
            pass

    def _build_all(self):
        self._setup_ttk_styles()
        self._build_header()
        self._build_status_bar()

        body = tk.Frame(self.root, bg=self.palette["bg"])
        body.pack(fill="both", expand=True)
        self._body = body

        self._build_sidebar(body)

        self._content_frame = tk.Frame(body, bg=self.palette["bg"])
        self._content_frame.pack(side="right", fill="both", expand=True, padx=20, pady=20)
        self._build_content_header()

        self._create_tabs()

        if self.pages:
            self.root.after(100, lambda: self._select_page(0))

    def _build_content_header(self):
        p = self.palette
        family = self.font_family
        header = tk.Frame(self._content_frame, bg=p["bg"])
        header.pack(fill="x", pady=(0, 8))

        left = tk.Frame(header, bg=p["bg"])
        left.pack(side="left", anchor="w")
        tk.Label(left, text="●", bg=p["bg"], fg=p["success"],
                 font=fa(7, "regular")).pack(side="left")
        tk.Label(left, text="متصل به پایگاه داده", bg=p["bg"],
                 fg=p["muted"], font=fa(8, "regular")).pack(side="left", padx=(5, 0))
        tk.Label(left, text=datetime.now().strftime("%Y-%m-%d"),
                 bg=p["bg"], fg=p["muted"], font=fa(8, "regular")).pack(
            side="left", padx=(12, 0))

        items = self._get_items()
        initial_title = items[0][1] if items else C.APP_TITLE
        self._page_title_label = tk.Label(
            header, text=f"میزکار  ›  {initial_title}", bg=p["bg"],
            fg=p["muted"], anchor="e", font=fa(8, "semibold"),
        )
        self._page_title_label.pack(side="right", anchor="e")
        self._page_subtitle_label = None

        tk.Frame(self._content_frame, height=1, bg=p["border"]).pack(
            fill="x", pady=(0, 12))

    def _build_header(self):
        p = self.palette
        family = self.font_family

        header = ctk.CTkFrame(self.root, height=80, corner_radius=0, fg_color=p["card"])
        header.pack(fill="x", side="top")
        header.pack_propagate(False)
        self._header_frame = header

        # ---------- برند (سمت راست) ----------
        brand = ctk.CTkFrame(header, fg_color="transparent")
        brand.pack(side="right", fill="y", padx=(18, 18))

        logo = ctk.CTkFrame(brand, width=40, height=40, corner_radius=12,
                            fg_color=p["accent"])
        logo.pack(side="right", pady=20)
        logo.pack_propagate(False)
        ctk.CTkLabel(logo, text="⚡", text_color="#FFFFFF",
                     font=ui_font(C.FONT_FAMILY, 18, "bold")).place(relx=0.5, rely=0.5, anchor="center")

        brand_text = ctk.CTkFrame(brand, fg_color="transparent")
        brand_text.pack(side="right", padx=(0, 10), pady=16)
        # برند انگلیسی با Inter؛ وزن SemiBold مطابق استاندارد تایپوگرافی.
        brand_family = getattr(self, "font_brand", "Inter")
        ctk.CTkLabel(brand_text, text="THE Eminence", text_color=p["text"],
                     font=ui_font(brand_family, 14, "semibold"),
                     anchor="e").pack(anchor="e")
        self._brand_tagline_label = ctk.CTkLabel(
            brand_text,
            text=f"PROFESSIONAL ELECTRICAL MANAGEMENT  •  v{C.APP_VERSION}",
            text_color=p["muted"], font=ui_font(brand_family, 7, "semibold"),
            anchor="e",
        )
        self._brand_tagline_label.pack(anchor="e", pady=(2, 0))

        # ---------- نوار جست‌وجو (وسط) ----------
        search = ctk.CTkFrame(header, fg_color=p["bg"], corner_radius=12,
                              border_width=1, border_color=p["border"],
                              height=40, cursor="hand2")
        search.pack(side="right", fill="x", expand=True, padx=18, pady=20)
        search.pack_propagate(False)
        search_hint = ctk.CTkLabel(
            search, text="جست‌وجو در پروژه‌ها، گزارش‌ها و کاربران",
            anchor="e", text_color=p["muted"], font=ui_font(C.FONT_FAMILY, 9, "regular"),
        )
        self._search_hint_label = search_hint
        search_hint.pack(side="right", fill="x", expand=True, padx=(14, 4))
        self._search_img = self._load_header_image("loupe.png", (20, 20))
        if self._search_img is not None:
            search_icon = ctk.CTkLabel(
                search, text="", image=self._search_img, width=28,
            )
        else:
            search_icon = ctk.CTkLabel(
                search, text="⌕", text_color=p["accent"], width=28,
                font=ui_font(C.FONT_FAMILY, 17, "bold"),
            )
        search_icon.pack(side="left", padx=(10, 12))
        for widget in (search, search_hint, search_icon):
            widget.bind("<Button-1>", lambda e: self._show_search())
        search.bind("<Enter>", lambda e: search.configure(border_color=p["accent"]))
        search.bind("<Leave>", lambda e: search.configure(border_color=p["border"]))

        # ---------- اکشن‌های سمت چپ ----------
        left = ctk.CTkFrame(header, fg_color="transparent")
        left.pack(side="left", fill="y", padx=(14, 16))
        self._build_header_profile(left)

        self._menu_img = self._load_header_image("arrow_menu.gif", (22, 22))
        menu_kwargs = {
            "width": 38, "height": 38, "corner_radius": 10,
            "fg_color": "transparent", "hover_color": p["active_bg"],
            "text_color": p["muted"], "font": ui_font(C.FONT_FAMILY, 16, "bold"),
            "command": self._toggle_sidebar,
        }
        if self._menu_img is not None:
            menu_kwargs.update(text="", image=self._menu_img)
        else:
            menu_kwargs.update(text="☰")
        self._toggle_sidebar_btn = ctk.CTkButton(left, **menu_kwargs)
        self._toggle_sidebar_btn.pack(side="right", pady=21)

        ctk.CTkButton(
            left, text="•••", width=38, height=38, corner_radius=10,
            fg_color="transparent", hover_color=p["active_bg"],
            text_color=p["muted"], font=ui_font(C.FONT_FAMILY, 13, "semibold"),
            command=self._show_header_menu,
        ).pack(side="right", padx=(0, 2), pady=21)

        zoom_controls = ctk.CTkFrame(
            left, fg_color="transparent", corner_radius=8,
        )
        zoom_controls.pack(side="right", padx=(0, 5), pady=21)
        ctk.CTkButton(
            zoom_controls, text="-", width=28, height=30, corner_radius=8,
            fg_color="transparent", hover_color=p["active_bg"],
            text_color=p["text"], font=ui_font(C.FONT_FAMILY, 13, "semibold"),
            command=self.zoom_controller.zoom_out,
        ).pack(side="left")
        self._zoom_percent_label = ctk.CTkLabel(
            zoom_controls, text="100%", width=42,
            text_color=p["muted"], font=ui_font(C.FONT_FAMILY, 9, "semibold"),
        )
        self._zoom_percent_label.pack(side="left")
        ctk.CTkButton(
            zoom_controls, text="+", width=28, height=30, corner_radius=8,
            fg_color="transparent", hover_color=p["active_bg"],
            text_color=p["text"], font=ui_font(C.FONT_FAMILY, 13, "semibold"),
            command=self.zoom_controller.zoom_in,
        ).pack(side="left")
        self._update_zoom_display(self.zoom_controller.scale)

        bell_wrap = ctk.CTkFrame(left, width=38, height=38, fg_color="transparent")
        bell_wrap.pack(side="right", padx=(0, 6), pady=21)
        bell_wrap.pack_propagate(False)
        self._news_icon = self._load_header_image("news.png", (22, 22))
        bell_kwargs = {
            "width": 38, "height": 38, "corner_radius": 10,
            "fg_color": "transparent", "hover_color": p["active_bg"],
            "text_color": p["secondary"], "font": ui_font(C.FONT_FAMILY, 15, "regular"),
            "command": self._show_notifications,
        }
        if self._news_icon is not None:
            bell_kwargs.update(text="", image=self._news_icon)
        else:
            bell_kwargs.update(text="🔔")
        self._bell_label = ctk.CTkButton(bell_wrap, **bell_kwargs)
        self._bell_label.place(relx=0.5, rely=0.5, anchor="center")
        self._bell_badge = tk.Label(
            bell_wrap, text="", bg=p["danger"], fg="#FFFFFF",
            font=fa(7, "semibold"), bd=0, padx=4, pady=0,
        )

        self._apply_header_density(self.zoom_controller.scale)

        tk.Frame(self.root, height=1, bg=p["border"]).pack(
            fill="x", side="top")

    def _update_zoom_display(self, _scale=None):
        controller = getattr(self, "zoom_controller", None)
        scale = _scale if _scale is not None else (
            controller.scale if controller else 1.0)
        try:
            apply_zoom_metrics(ttk.Style(self.root), scale)
        except Exception:
            pass
        if self._zoom_percent_label is None:
            return
        try:
            if self._zoom_percent_label.winfo_exists():
                percent = (controller.percent if controller
                           else int(round(scale * 100)))
                self._zoom_percent_label.configure(text=f"{percent}%")
        except tk.TclError:
            self._zoom_percent_label = None
        self._apply_header_density(scale)

    def _apply_header_density(self, scale):
        """Trim secondary header text so nothing is clipped at high zoom."""
        compact = float(scale) >= 1.3
        tagline = getattr(self, "_brand_tagline_label", None)
        if tagline is not None:
            try:
                tagline.configure(
                    text=(f"v{C.APP_VERSION}" if compact else
                          f"PROFESSIONAL ELECTRICAL MANAGEMENT  •  "
                          f"v{C.APP_VERSION}"))
            except tk.TclError:
                self._brand_tagline_label = None
        hint = getattr(self, "_search_hint_label", None)
        if hint is not None:
            try:
                hint.configure(
                    text=("جست‌وجو…" if compact else
                          "جست‌وجو در پروژه‌ها، گزارش‌ها و کاربران"))
            except tk.TclError:
                self._search_hint_label = None
        role = getattr(self, "_profile_role_label", None)
        if role is not None:
            try:
                role.configure(
                    text="" if compact else self._profile_role_text)
            except tk.TclError:
                self._profile_role_label = None

    def _build_header_profile(self, left):
        p = self.palette
        family = self.font_family

        if self.current_user:
            try:
                un = self.current_user.get("full_name") or self.current_user["username"]
            except AttributeError:
                un = self.current_user["full_name"] or self.current_user["username"]
            role = {"admin": "مدیر", "engineer": "مهندس", "viewer": "ناظر"}.get(
                self.current_user["role"], ""
            )
            profile = ctk.CTkFrame(left, fg_color="transparent", cursor="hand2")
            profile.pack(side="left", padx=(10, 0), pady=13)

            from electrocalc.utils.avatar import get_avatar
            avatar = get_avatar(self.current_user, 36)
            profile_widgets = [profile]
            if avatar:
                lbl_av = ctk.CTkLabel(profile, image=avatar, text="", width=36)
                lbl_av.image = avatar
                self._avatar_ref = avatar
                lbl_av.pack(side="left", padx=(10, 0))
                profile_widgets.append(lbl_av)
            profile_text = ctk.CTkFrame(profile, fg_color="transparent")
            profile_text.pack(side="left", padx=(4, 2))
            name_lbl = ctk.CTkLabel(profile_text, text=un, text_color=p["text"],
                                    font=ui_font(C.FONT_FAMILY, 9, "semibold"), anchor="e")
            name_lbl.pack(anchor="e")
            role_lbl = ctk.CTkLabel(profile_text, text=role, text_color=p["muted"],
                                    font=ui_font(C.FONT_FAMILY, 8, "regular"), anchor="e")
            role_lbl.pack(anchor="e")
            self._profile_role_text = role
            self._profile_role_label = role_lbl
            for widget in (*profile_widgets, profile_text, name_lbl, role_lbl):
                widget.bind("<Button-1>", lambda e: self._change_my_profile())

        if self._has_timer_permission():
            chip = ctk.CTkFrame(left, fg_color=p["active_bg"], corner_radius=10)
            chip.pack(side="left", padx=(10, 0), pady=18)
            self._timer_label = ctk.CTkLabel(
                chip, text="00:00:00", text_color=p["text"],
                font=ui_font(self.font_mono, 10, "bold"),
            )
            self._timer_label.pack(side="left", padx=(10, 4), pady=4)
            self._proj_label = ctk.CTkLabel(
                chip, text="بدون پروژه", text_color=p["muted"],
                font=ui_font(C.FONT_FAMILY, 8, "regular"),
            )
            self._proj_label.pack(side="left", padx=4)
            self._change_btn = ctk.CTkButton(
                chip, text="تغییر پروژه", width=76, height=24, corner_radius=8,
                fg_color="transparent", hover_color=p["card"],
                text_color=p["accent"], font=ui_font(C.FONT_FAMILY, 8, "semibold"),
                command=self._change_project,
            )
            self._change_btn.pack(side="left", padx=(2, 6))

    def _show_header_menu(self):
        menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=self.palette["card"],
            fg=self.palette["text"],
            activebackground=self.palette["active_bg"],
            activeforeground=self.palette["accent"],
            font=(self.font_family, 10),
        )
        if self.current_user:
            menu.add_command(label="ویرایش پروفایل", command=self._change_my_profile)
            menu.add_command(label="تغییر رمز عبور", command=self._change_my_password)
            menu.add_separator()
        menu.add_command(label="تغییر پوسته", command=self._show_theme_menu)
        if self._can("export_data"):
            menu.add_command(label="خروجی PDF", command=self.export_pdf)
            menu.add_command(label="خروجی Excel", command=self.export_excel)
        menu.add_separator()
        menu.add_command(label="خروج از حساب", command=self.on_close)
        try:
            menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
        finally:
            menu.grab_release()

    def _build_sidebar(self, parent):
        p = self.palette
        family = self.font_family
        collapsed = self._sidebar_collapsed
        width = 86 if collapsed else 254

        side = ctk.CTkFrame(parent, width=width, corner_radius=0, fg_color=p["sidebar"],
                            border_width=0)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        self._sidebar_frame = side

        head = ctk.CTkFrame(side, height=62, corner_radius=0, fg_color="transparent")
        head.pack(fill="x", pady=(8, 0))
        head.pack_propagate(False)
        logo = ctk.CTkFrame(head, width=38, height=38, corner_radius=12,
                            fg_color=p["active_bg"])
        logo.pack(side="right", padx=(0, 12) if not collapsed else 0, pady=12)
        logo.pack_propagate(False)
        ctk.CTkLabel(logo, text="⚡", text_color=p["accent"],
                     font=ui_font(C.FONT_FAMILY, 17, "bold")).place(relx=0.5, rely=0.5, anchor="center")
        if not collapsed:
            brand = ctk.CTkFrame(head, fg_color="transparent")
            brand.pack(side="right", fill="y", pady=10)
            ctk.CTkLabel(brand, text="THE Eminence", text_color=p["text"],
                         font=ui_font(getattr(self, "font_brand", "Inter"),
                                      10, "semibold"),
                         anchor="e").pack(anchor="e")
            ctk.CTkLabel(brand, text="میزکار مدیریت پروژه", text_color=p["muted"],
                         font=ui_font(C.FONT_FAMILY, 8, "regular"), anchor="e").pack(anchor="e")

        divider = ctk.CTkFrame(side, height=1, corner_radius=0, fg_color=p["border"])
        divider.pack(fill="x", padx=16, pady=(4, 10))

        bottom = ctk.CTkFrame(side, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", pady=10)

        nav = ctk.CTkFrame(bottom, fg_color="transparent")
        nav.pack(fill="x", padx=12, pady=(0, 4))
        nav_btn_kw = dict(width=30, height=22, corner_radius=8,
                          fg_color=p.get("active_bg", p["card"]),
                          hover_color=p["border"], text_color=p["muted"],
                          font=ui_font(C.FONT_FAMILY, 9, "bold"))
        ctk.CTkButton(nav, text="▲", command=lambda: self._sidebar_scroll_step(-1),
                      **nav_btn_kw).pack(side="right", expand=True, padx=2)
        ctk.CTkButton(nav, text="▼", command=lambda: self._sidebar_scroll_step(1),
                      **nav_btn_kw).pack(side="left", expand=True, padx=2)

        version_chip = ctk.CTkFrame(
            bottom, fg_color=p.get("surface_alt", p["active_bg"]),
            corner_radius=9,
        )
        version_chip.pack(padx=12)
        ctk.CTkLabel(
            version_chip,
            text=f"v{C.APP_VERSION}" if collapsed else f"THE Eminence  •  نسخه {C.APP_VERSION}",
            text_color=p["muted"], font=ui_font(C.FONT_FAMILY, 8, "regular"),
        ).pack(padx=10, pady=4)

        items_frame = ctk.CTkScrollableFrame(
            side,
            fg_color="transparent",
            corner_radius=0,
            scrollbar_button_color=p["border"],
            scrollbar_button_hover_color=p["muted"],
        )
        items_frame.pack(fill="both", expand=True, padx=6, pady=(0, 4))
        self._sidebar_items_frame = items_frame
        self._setup_sidebar_scroll(items_frame)

        if not collapsed:
            ctk.CTkLabel(
                items_frame, text="فضای کاری", fg_color="transparent",
                text_color=p["muted"], anchor="e",
                font=ui_font(C.FONT_FAMILY, 8, "semibold"),
            ).pack(fill="x", padx=12, pady=(2, 6))

        self._pin_header = ctk.CTkLabel(
            items_frame, text="📌 پین‌شده", fg_color="transparent",
            text_color=p["accent"], anchor="e",
            font=ui_font(C.FONT_FAMILY, 8, "semibold"),
        )

        items = self._get_items()
        self._sidebar_item_modules = [it[2] for it in items]
        self.sidebar_buttons = [None] * len(items)
        for idx, (icon, label, module_path, _cls) in enumerate(items):
            self.sidebar_buttons[idx] = SidebarButton(
                items_frame, icon, label,
                lambda i=idx: self._select_page(i),
                self.palette, collapsed=collapsed,
                pinned=module_path in self._pinned_tabs,
                on_pin_toggle=lambda i=idx: self._toggle_pin(i),
                on_context_menu=lambda e, i=idx: self._show_pin_menu(e, i),
            )
        self._apply_sidebar_order()

    # ── پین تب‌ها ──────────────────────────────────────────────

    def _load_pinned_tabs(self):
        try:
            import json
            from electrocalc.utils.paths import data_dir
            f = data_dir() / "pinned_tabs.json"
            if not f.exists():
                return set()
            data = json.loads(f.read_text("utf-8"))
            uname = (self.current_user or {}).get("username", "")
            return set(data.get(uname, []))
        except Exception:
            return set()

    def _save_pinned_tabs(self):
        try:
            import json
            from electrocalc.utils.paths import data_dir
            f = data_dir() / "pinned_tabs.json"
            data = {}
            if f.exists():
                try:
                    data = json.loads(f.read_text("utf-8"))
                except Exception:
                    data = {}
            uname = (self.current_user or {}).get("username", "")
            data[uname] = sorted(self._pinned_tabs)
            f.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                         "utf-8")
        except Exception:
            pass

    def _apply_sidebar_order(self):
        frame = getattr(self, "_sidebar_items_frame", None)
        buttons = getattr(self, "sidebar_buttons", [])
        if frame is None or not buttons:
            return
        modules = getattr(self, "_sidebar_item_modules", [])
        pinned_idx = [i for i, m in enumerate(modules)
                      if m in self._pinned_tabs]
        pinned_set = set(pinned_idx)
        rest_idx = [i for i in range(len(buttons)) if i not in pinned_set]

        for b in buttons:
            if b is not None:
                b.pack_forget()
        header = getattr(self, "_pin_header", None)
        if header is not None:
            header.pack_forget()

        if pinned_idx and not self._sidebar_collapsed and header is not None:
            header.pack(fill="x", padx=12, pady=(4, 2))
        for i in pinned_idx + rest_idx:
            b = buttons[i]
            if b is not None:
                b.pack(fill="x", pady=2)

    def _toggle_pin(self, idx):
        if idx < 0 or idx >= len(self._sidebar_item_modules):
            return
        mod = self._sidebar_item_modules[idx]
        if mod in self._pinned_tabs:
            self._pinned_tabs.discard(mod)
        else:
            self._pinned_tabs.add(mod)
        self._save_pinned_tabs()
        btn = self.sidebar_buttons[idx]
        if btn is not None:
            btn.set_pinned(mod in self._pinned_tabs)
        self._apply_sidebar_order()

    def _show_pin_menu(self, event, idx):
        try:
            if idx < 0 or idx >= len(self._sidebar_item_modules):
                return
            mod = self._sidebar_item_modules[idx]
            pinned = mod in self._pinned_tabs
            menu = tk.Menu(self.root, tearoff=0)
            menu.add_command(
                label="📌 حذف از پین" if pinned else "📌 پین کردن تب",
                command=lambda: self._toggle_pin(idx))
            menu.tk_popup(event.x_root, event.y_root)
        except Exception:
            pass

    # ── اسکرول سایدبار ─────────────────────────────────────────

    def _sidebar_scroll_canvas(self):
        frame = getattr(self, "_sidebar_items_frame", None)
        if frame is None:
            return None
        try:
            return frame._parent_canvas
        except Exception:
            return None

    def _setup_sidebar_scroll(self, items_frame):
        """اسکرول چرخ ماوس با سرعت قابل‌تنظیم کاربر روی فهرست تب‌ها.

        اسکرول داخلی CTkScrollableFrame سرعت ثابتی دارد؛ اینجا غیرفعال و
        با همان تنظیم «سرعت اسکرول» برنامه جایگزین می‌شود. بایندینگ سراسری
        است اما فقط وقتی نشانگر روی سایدبار است عمل می‌کند، پس اسکرول محتوای
        تب‌ها مختل نمی‌شود.
        """
        try:
            items_frame._check_if_valid_scroll = lambda widget: False
        except Exception:
            pass
        root = self.root
        for seq, funcid in getattr(self, "_sidebar_wheel_bindings", []):
            try:
                root.unbind_all(seq, funcid)
            except Exception:
                pass
        self._sidebar_wheel_bindings = []

        def _wheel(event):
            self._on_sidebar_wheel(event, items_frame)

        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            try:
                funcid = root.bind_all(seq, _wheel, add="+")
                self._sidebar_wheel_bindings.append((seq, funcid))
            except tk.TclError:
                pass

    def _on_sidebar_wheel(self, event, items_frame):
        try:
            if not items_frame.winfo_exists():
                return
            node = getattr(event, "widget", None)
            canvas = getattr(items_frame, "_parent_canvas", None)
            parent_frame = getattr(items_frame, "_parent_frame", None)
            inside = False
            while node is not None:
                if node is items_frame or node is parent_frame or node is canvas:
                    inside = True
                    break
                node = getattr(node, "master", None)
            if not inside or canvas is None:
                return
            delta = getattr(event, "delta", 0) or 0
            if not delta:
                num = getattr(event, "num", 0)
                if num == 4:
                    delta = 120
                elif num == 5:
                    delta = -120
            if not delta:
                return
            from electrocalc.ui import scrollable_frame as _sf
            speed = float(getattr(_sf, "_current_speed", 0.5))
            step = int(round(-delta / 120.0 * speed * 30))
            if step:
                canvas.yview_scroll(step, "units")
        except Exception:
            pass

    def _sidebar_scroll_step(self, direction):
        """اسکرول نرم یک صفحه با دکمه‌های ▲/▼."""
        canvas = self._sidebar_scroll_canvas()
        if canvas is None:
            return
        try:
            from electrocalc.ui import scrollable_frame as _sf
            speed = float(getattr(_sf, "_current_speed", 0.5))
        except Exception:
            speed = 0.5
        per = direction * max(4, int(24 * speed))
        for i in range(6):
            self.root.after(
                14 * i,
                lambda p=per: self._sidebar_yview_scroll(canvas, p))

    @staticmethod
    def _sidebar_yview_scroll(canvas, step):
        try:
            if canvas.winfo_exists():
                canvas.yview_scroll(step, "units")
        except Exception:
            pass

    def _ensure_sidebar_visible(self, idx):
        """تب انتخاب‌شده را در صورت خارج‌شدن از دید، به داخل اسکرول می‌آورد."""
        try:
            buttons = getattr(self, "sidebar_buttons", [])
            canvas = self._sidebar_scroll_canvas()
            if canvas is None or idx < 0 or idx >= len(buttons):
                return
            btn = buttons[idx]

            def _reveal():
                try:
                    if not btn.winfo_exists() or not canvas.winfo_exists():
                        return
                    top = btn.winfo_rooty()
                    bottom = top + btn.winfo_height()
                    ctop = canvas.winfo_rooty()
                    cbottom = ctop + canvas.winfo_height()
                    if top >= ctop + 4 and bottom <= cbottom - 4:
                        return
                    region = canvas.bbox("all")
                    if not region:
                        return
                    content_h = region[3] - region[1]
                    view_h = canvas.winfo_height()
                    if content_h <= view_h + 4:
                        return
                    f0, _f1 = canvas.yview()
                    scroll_px = f0 * content_h
                    content_top = (top - ctop) + scroll_px
                    if bottom > cbottom - 4:
                        desired = (content_top + btn.winfo_height()
                                   - view_h + 12)
                    else:
                        desired = content_top - 12
                    max_scroll = max(0, content_h - view_h)
                    frac = max(0.0, min(max_scroll, desired)) / content_h
                    canvas.yview_moveto(frac)
                except Exception:
                    pass

            self.root.after_idle(_reveal)
        except Exception:
            pass

    def _get_common_items(self, icons):
        return [
            (icons["home"], "خانه", "electrocalc.ui.tabs.home_tab", "HomeTab"),
            (icons["reports"], "تقویم کارگاه", "electrocalc.ui.tabs.calendar_tab", "CalendarTab"),
            (icons["projects"], "پروژه‌ها", "electrocalc.ui.tabs.projects_tab", "ProjectsTab"),
            (icons["reports"], "گزارش‌ها", "electrocalc.ui.tabs.reports_tab", "ReportsTab"),
            (icons["timesheet"], "ساعات کار", "electrocalc.ui.tabs.timesheet_tab", "TimesheetTab"),
            (icons["materials"], "مصالح", "electrocalc.ui.tabs.materials_tab", "MaterialsTab"),
            (icons["expenses"], "هزینه‌ها", "electrocalc.ui.tabs.expenses_tab", "ExpensesTab"),
            (icons["files"], "فایل‌ها", "electrocalc.ui.tabs.files_tab", "FilesTab"),
            (icons["approvals"], "درخواست مصالح", "electrocalc.ui.tabs.requests_tab", "RequestsTab"),
            (icons["approvals"], "وظایف", "electrocalc.ui.tabs.tasks_tab", "TasksTab"),
            (icons["messages"], "پیام‌ها", "electrocalc.ui.tabs.messages_tab", "MessagesTab"),
            (icons["ohm"], "ماشین حساب", "electrocalc.ui.tabs.calculator_tab", "CalculatorTab"),
            (icons["power"], "ماشین حساب مهندسی", "electrocalc.ui.tabs.scientific_tab", "ScientificTab"),
            (icons["education"], "آموزش", "electrocalc.ui.tabs.education_tab", "EducationTab"),
        ]

    def _get_admin_items(self, icons):
        top = [
            (icons["dashboard"], "داشبورد", "electrocalc.ui.tabs.dashboard_tab", "DashboardTab"),
            (icons["users"], "عملکرد", "electrocalc.ui.tabs.performance_tab", "PerformanceTab"),
            (icons["expenses"], "مالی پروژه", "electrocalc.ui.tabs.finance_tab", "FinanceTab"),
            (icons["expenses"], "فاکتور", "electrocalc.ui.tabs.invoices_tab", "InvoicesTab"),
            (icons["expenses"], "حقوق و دستمزد", "electrocalc.ui.tabs.payroll_tab", "PayrollTab"),
        ]

        bottom = [
            (icons["materials"], "انبار", "electrocalc.ui.tabs.warehouse_tab", "WarehouseTab"),
            (icons["approvals"], "تأییدها", "electrocalc.ui.tabs.approvals_tab", "ApprovalsTab"),
            (icons["users"], "مشتریان", "electrocalc.ui.tabs.customers_tab", "CustomersTab"),
            (icons["users"], "کاربران", "electrocalc.ui.tabs.users_tab", "UsersTab"),
            (icons["company"], "اطلاعات شرکت", "electrocalc.ui.tabs.company_tab", "CompanyTab"),
            (icons["backup"], "پشتیبان‌گیری", "electrocalc.ui.tabs.backup_tab", "BackupTab"),
            (icons["audit"], "ثبت فعالیت‌ها", "electrocalc.ui.tabs.audit_tab", "AuditTab"),
            (icons["health"], "سلامت دیتابیس", "electrocalc.ui.tabs.health_tab", "HealthTab"),
            (icons["settings"], "تنظیمات", "electrocalc.ui.tabs.settings_tab", "SettingsTab"),
        ]

        return top, bottom

    def _get_engineer_items(self, icons):
        return [
            (icons["settings"], "تنظیمات", "electrocalc.ui.tabs.settings_tab", "SettingsTab"),
        ]

    def _get_items(self):
        icons = themes_module.get_icons(self.current_theme)
        common = self._get_common_items(icons)
        admin_top, admin_bottom = self._get_admin_items(icons)
        engineer = self._get_engineer_items(icons)

        candidates = (
            common[0:1] + admin_top + common[1:] + admin_bottom + engineer
        )
        seen_modules = set()
        items = []
        for item in candidates:
            module_path = item[2]
            if module_path in seen_modules:
                continue
            seen_modules.add(module_path)
            if self._can_view_module(module_path):
                items.append(item)
        return items

    def _can_view_module(self, module_path):
        if not self.current_user:
            return False
        try:
            from electrocalc.auth import permissions as perms_module
            if perms_module.is_superadmin(self.current_user):
                return True
            return perms_module.can_view_tab(self.current_user, module_path)
        except Exception as e:
            log.error(f"خطا در بررسی دسترسی تب {module_path}: {e}")
            return False

    def _create_tabs(self):
        items = self._get_items()
        self.pages = []
        self._tab_classes = {}
        self._built = []

        for idx, (icon, label, module_path, class_name) in enumerate(items):
            placeholder = tk.Frame(self._content_frame, bg=self.palette["bg"])
            self.pages.append(placeholder)
            self._built.append(False)
            self._tab_classes[idx] = (label, module_path, class_name)

        self._build_tab(0)

    def _build_tab(self, idx):
        if idx < 0 or idx >= len(self.pages):
            return
        if self._built[idx]:
            return
        if idx not in self._tab_classes:
            return

        label, module_path, class_name = self._tab_classes[idx]

        try:
            try:
                self.pages[idx].destroy()
            except Exception:
                pass

            mod = __import__(module_path, fromlist=[class_name])
            TabCls = getattr(mod, class_name)
            page = TabCls(self._content_frame, self)
            self.pages[idx] = page
            self._built[idx] = True

            log.info(f"✅ تب «{label}» ساخته شد")

        except Exception as e:
            tb = traceback.format_exc()
            log.error(f"❌ خطا در ساخت تب «{label}»:\n{tb}")
            self.pages[idx] = self._placeholder_page(label, str(e))
            self._built[idx] = True

    def _placeholder_page(self, title, error):
        frame = tk.Frame(self._content_frame, bg=self.palette["bg"], padx=20, pady=20)
        tk.Label(frame, text=f"⚠️  تب «{title}» بارگذاری نشد", font=(self.font_family, 16, "bold"), bg=self.palette["bg"], fg=self.palette["danger"], anchor="e", justify="right").pack(anchor="e", pady=(0, 15))
        tk.Label(frame, text="خطا:", font=(self.font_family, 11, "bold"), bg=self.palette["bg"], fg=self.palette["text"], anchor="e", justify="right").pack(anchor="e", pady=(0, 5))
        tk.Label(frame, text=error, font=mono(9, "regular"), bg=self.palette["bg"], fg=self.palette["danger"], wraplength=700, justify="right", anchor="e").pack(anchor="e", pady=(0, 15))
        return frame

    def _toggle_sidebar(self):
        prev_page = self.current_page
        self._sidebar_collapsed = not self._sidebar_collapsed

        if self._sidebar_frame:
            self._sidebar_frame.destroy()
        if self._content_frame:
            self._content_frame.destroy()

        self.pages.clear()
        self.sidebar_buttons.clear()
        self._tab_classes = {}
        self._built = []
        self.current_page = -1

        self._build_sidebar(self._body)
        self._content_frame = tk.Frame(self._body, bg=self.palette["bg"])
        self._content_frame.pack(side="right", fill="both", expand=True, padx=20, pady=20)
        self._build_content_header()
        self._create_tabs()

        if 0 <= prev_page < len(self.pages):
            self.root.after(100, lambda: self._select_page(prev_page))
        elif self.pages:
            self.root.after(100, lambda: self._select_page(0))

    def _build_status_bar(self):
        p = self.palette
        status_bg = p.get("status_bar", p["card"])
        tk.Frame(self.root, height=1, bg=p["border"]).pack(
            fill="x", side="bottom")
        bar = ctk.CTkFrame(self.root, height=32, corner_radius=0,
                           fg_color=status_bg, border_width=0)
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)
        self.status_var = tk.StringVar(value="آماده")
        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.pack(side="right", padx=18)
        ctk.CTkLabel(
            right, text="●", text_color=p["success"],
            font=ui_font(self.font_family, 7),
        ).pack(side="right", padx=(0, 6))
        ctk.CTkLabel(
            right, textvariable=self.status_var, text_color=p["muted"],
            font=ui_font(self.font_family, 8), anchor="e",
        ).pack(side="right")
        ctk.CTkLabel(
            bar, text=f"THE Eminence  •  نسخه {C.APP_VERSION}",
            text_color=p["muted"], font=ui_font(self.font_family, 8), anchor="w",
        ).pack(side="left", padx=18)

    def _find_treeview(self, widget):
        try:
            if widget.winfo_class() == "Treeview":
                return widget
        except Exception:
            pass

        try:
            if hasattr(widget, "inner"):
                r = self._find_treeview(widget.inner)
                if r:
                    return r
        except Exception:
            pass

        try:
            for child in widget.winfo_children():
                r = self._find_treeview(child)
                if r:
                    return r
        except Exception:
            pass

        return None

    def _get_current_tree_data(self):
        if self.current_page < 0 or self.current_page >= len(self.pages):
            return None

        page = self.pages[self.current_page]
        tree = self._find_treeview(page)
        if not tree:
            return None

        try:
            cols = tree["columns"]
            if not cols:
                return None
            headers = [tree.heading(c).get("text", c) for c in cols]
        except Exception:
            return None

        rows = []
        for item in tree.get_children():
            vals = tree.item(item, "values")
            rows.append(tuple(vals))

        if not rows:
            return None

        return headers, rows

    def _get_tab_name(self):
        info = self._tab_classes.get(self.current_page, ("خروجی",))
        return info[0] if info else "خروجی"

    def export_excel(self):
        if not self._can("export_data"):
            messagebox.showerror("دسترسی", "مجوز خروجی گرفتن را ندارید.")
            return
        try:
            data = self._get_current_tree_data()
            if not data:
                messagebox.showwarning("هشدار", "این تب جدول نداره یا خالیه.")
                return

            headers, rows = data
            from electrocalc.core import export

            tab_name = self._get_tab_name()
            path = export.export_to_excel(headers, rows, title=tab_name)
            messagebox.showinfo("موفق", f"ذخیره شد:\n{path}")
            try:
                os.startfile(str(Path(path).parent))
            except Exception:
                pass
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطا", str(e))

    def export_pdf(self):
        if not self._can("export_data"):
            messagebox.showerror("دسترسی", "مجوز خروجی گرفتن را ندارید.")
            return
        try:
            data = self._get_current_tree_data()
            if not data:
                messagebox.showwarning("هشدار", "این تب جدول نداره یا خالیه.")
                return

            headers, rows = data
            from electrocalc.core import export

            tab_name = self._get_tab_name()
            path = export.export_to_pdf(headers, rows, title=tab_name)
            messagebox.showinfo("موفق", f"ذخیره شد:\n{path}")
            try:
                os.startfile(path)
            except Exception:
                pass
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطا", str(e))

    def _show_search(self):
        from electrocalc.ui.search_dialog import SearchDialog
        dlg = SearchDialog(self.root, self.palette, self)
        dlg.show()

    def _goto_tab_by_name(self, name):
        for idx, (_, label, _, _) in enumerate(self._get_items()):
            if label == name and idx < len(self.pages):
                self._select_page(idx)
                return

    def _show_notifications(self):
        if not self.current_user:
            return
        from electrocalc.ui.notifications_panel import NotificationsPanel
        panel = NotificationsPanel(self.root, self.current_user["username"], self.palette, self)
        x = self.root.winfo_rootx() + self.root.winfo_width() - 400
        y = self.root.winfo_rooty() + 75
        panel.show(x, y)

    def _update_bell_badge(self):
        if not self.current_user:
            return
        if not self._bell_label:
            return
        try:
            if not self._bell_label.winfo_exists():
                return
            from electrocalc.core import notifications as notif_module
            count = notif_module.count_unread(self.current_user["username"])
            if count > 0 and self._bell_badge is not None:
                self._bell_badge.configure(text=str(count) if count < 100 else "99+")
                self._bell_badge.place(relx=0.82, rely=0.16, anchor="center")
                self._bell_label.configure(text_color=self.palette["accent"])
            else:
                if self._bell_badge is not None:
                    self._bell_badge.place_forget()
                self._bell_label.configure(text_color=self.palette["secondary"])
        except Exception:
            pass

    def _start_notification_check(self):
        self._cancel_job("_notif_job")

        def check():
            self._notif_job = None
            if self._closing:
                return
            try:
                self._update_bell_badge()
            except Exception:
                pass
            if self._closing:
                return
            try:
                if self.root.winfo_exists():
                    self._notif_job = self.root.after(15000, check)
            except Exception:
                self._notif_job = None

        try:
            self._notif_job = self.root.after(2000, check)
        except Exception:
            self._notif_job = None

    def _show_theme_menu(self):
        menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=self.palette["card"],
            fg=self.palette["text"],
            activebackground=self.palette["active_bg"],
            activeforeground=self.palette["accent"],
            font=(self.font_family, 10),
        )
        for key in themes_module.get_names():
            theme = themes_module.THEMES[key]
            prefix = "✅  " if key == self.current_theme else "    "
            menu.add_command(
                label=f"{prefix}{theme['name']}",
                command=lambda k=key: self.set_theme(k),
            )
        try:
            menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
        finally:
            menu.grab_release()

    def set_theme(self, theme_key):
        if theme_key not in themes_module.get_names():
            return
        if theme_key == self.current_theme:
            return

        try:
            from electrocalc.core import settings as st
            st.set_setting("app_theme", theme_key)
        except Exception:
            pass

        self.current_theme = theme_key
        themes_module.apply_to_constants(theme_key)
        self.palette = themes_module.get_palette(theme_key)
        self.palette["font_family"] = self.font_family

        configure_appearance(self.palette["bg"])
        self.reload_ui()

    def reload_ui(self):
        if self._closing:
            return
        prev_page = self.current_page

        self._cancel_job("_check_job")
        self._cancel_job("_timer_job")
        self._cancel_job("_notif_job")

        for child in self.root.winfo_children():
            try:
                child.destroy()
            except Exception:
                pass

        self.pages.clear()
        self.sidebar_buttons.clear()
        self._tab_classes = {}
        self._built = []
        self.current_page = -1

        self._avatar_ref = None
        self._sidebar_frame = None
        self._content_frame = None
        self._bell_label = None
        self._bell_badge = None
        self._zoom_percent_label = None
        self._toggle_sidebar_btn = None
        self._change_btn = None
        self._proj_label = None
        self._timer_label = None

        self.scroll_mode = get_scroll_mode()
        self.scroll_speed = get_scroll_speed()

        # customtkinter متد configure ریشه را بازنویسی می‌کند؛ مستقیم از Tk استفاده می‌کنیم
        try:
            tk.Misc.configure(self.root, bg=self.palette["bg"])
        except tk.TclError:
            pass
        self._build_all()

        if 0 <= prev_page < len(self.pages):
            self.root.after(150, lambda: self._select_page(prev_page))
        elif self.pages:
            self.root.after(150, lambda: self._select_page(0))

        self._start_active_check()
        self._start_notification_check()
        if self._has_timer_permission() and self._session_id:
            self._tick_timer()

        log.info("UI بازسازی شد")

    def _start_session_timer(self):
        if not self.current_user or self._closing:
            return
        self._cancel_job("_timer_job")
        try:
            self._session_id = timer_module.start_session(self.current_user["username"])
            self._session_seconds = 0
            self._session_started_at = time.monotonic()
            self._tick_timer()
            log.info(f"جلسه شروع شد: id={self._session_id}")
        except Exception as e:
            log.error(f"خطا در شروع جلسه: {e}")

    def _tick_timer(self):
        self._timer_job = None
        if self._closing or not getattr(self, "_session_id", None):
            return
        try:
            if not self.root.winfo_exists():
                return
        except Exception:
            return

        self._session_seconds += 1
        try:
            if self._timer_label is not None and self._timer_label.winfo_exists():
                self._timer_label.configure(
                    text=f"⏱  {_fmt_elapsed(self._session_seconds)}"
                )
        except Exception:
            pass

        if self._session_seconds % 60 == 0:
            try:
                timer_module.ping(self._session_id)
            except Exception:
                pass

        if self._closing:
            return
        try:
            self._timer_job = self.root.after(1000, self._tick_timer)
        except Exception:
            self._timer_job = None

    def _end_session(self):
        self._cancel_job("_timer_job")
        if not getattr(self, "_session_id", None):
            return

        try:
            ts_id = timer_module.end_session(self._session_id)
            if ts_id:
                log.info(f"جلسه ذخیره شد: timesheet_id={ts_id}")
        except Exception as e:
            log.error(f"خطا در بستن جلسه: {e}")
        finally:
            self._session_id = None

    def _change_project(self):
        from electrocalc.core import projects as proj

        user = self.current_user
        if not user:
            return

        items = proj.list_projects_for_user(user["username"])

        win = tk.Toplevel(self.root)
        win.title("تغییر پروژه")
        win.configure(bg=self.palette["bg"])
        win.transient(self.root)
        win.grab_set()

        fit_dialog(win, 420, 480, self.root)

        tk.Label(win, text="📁  انتخاب پروژه", font=(self.font_family, 16, "bold"), bg=self.palette["bg"], fg=self.palette["accent"], anchor="e", justify="right").pack(fill="x", padx=24, pady=(20, 8))
        tk.Label(win, text="پروژه‌ای که روش کار می‌کنی را انتخاب کن", font=(self.font_family, 9), bg=self.palette["bg"], fg=self.palette["muted"], anchor="e", justify="right").pack(fill="x", padx=24, pady=(0, 15))

        list_frame = tk.Frame(win, bg=self.palette["bg"])
        list_frame.pack(fill="both", expand=True, padx=30)

        listbox = tk.Listbox(
            list_frame,
            font=(self.font_family, 11),
            activestyle="none",
            selectbackground=self.palette["accent"],
            selectforeground="#FFFFFF",
            justify="right",
            bg=self.palette["card"],
            fg=self.palette["text"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=self.palette["border"],
        )
        sb = ttk.Scrollbar(list_frame, orient="vertical", command=listbox.yview)
        listbox.configure(yscrollcommand=sb.set)
        sb.pack(side="left", fill="y")
        listbox.pack(side="right", fill="both", expand=True)

        listbox.insert(tk.END, "🚫  بدون پروژه")
        pid_map = [None]
        for p in items:
            status_fa = project_status_fa(p["status"])
            listbox.insert(tk.END, f"📁  {p['name']}  —  {status_fa}")
            pid_map.append(p["id"])

        if self._current_project_id is None:
            listbox.selection_set(0)
        else:
            for i, pid in enumerate(pid_map):
                if pid == self._current_project_id:
                    listbox.selection_set(i)
                    listbox.see(i)
                    break

        def do_change():
            sel = listbox.curselection()
            if not sel:
                messagebox.showwarning("هشدار", "یک پروژه انتخاب کن.", parent=win)
                return
            idx = sel[0]
            new_pid = pid_map[idx]
            new_name = "بدون پروژه"
            if new_pid is not None:
                for p in items:
                    if p["id"] == new_pid:
                        new_name = p["name"]
                        break

            try:
                if getattr(self, "_session_id", None):
                    new_sid = timer_module.change_project(self._session_id, new_pid)
                    if new_sid:
                        self._session_id = new_sid

                self._current_project_id = new_pid
                self._proj_label.configure(text=f"📁  {new_name}")
                win.destroy()
            except Exception as e:
                messagebox.showerror("خطا", str(e), parent=win)

        def do_cancel():
            win.destroy()

        btns = tk.Frame(win, bg=self.palette["bg"])
        btns.pack(pady=15)
        pill_button(btns, "انتخاب", command=do_change).pack(side="left", padx=5, ipadx=20, ipady=8)
        pill_button(btns, "انصراف", command=do_cancel).pack(side="left", padx=5, ipadx=20, ipady=8)

        listbox.bind("<Double-1>", lambda e: do_change())
        win.bind("<Return>", lambda e: do_change())
        win.bind("<Escape>", lambda e: do_cancel())

    def _start_active_check(self):
        if not self.current_user or self._closing:
            return
        self._cancel_job("_check_job")

        def check():
            self._check_job = None
            if self._closing:
                return

            token = (self.current_user or {}).get("session_token")
            fresh = None
            try:
                if token:
                    from electrocalc.auth import sessions as sessions_module
                    info = sessions_module.validate_token(
                        token, platform="windows"
                    )
                    fresh = dict(info["user"])
                    fresh["session_token"] = token
                    fresh["session_id"] = info["session_id"]
                    fresh["platform"] = info["platform"]
                    fresh["device_id"] = info["device_id"]
                else:
                    from electrocalc.auth import users as users_module
                    u = users_module.get_user(self.current_user["username"])
                    if not u or not u["active"]:
                        self._kick_session(
                            "حساب کاربری شما توسط مدیر غیرفعال شد."
                        )
                        return
                    fresh = dict(u)
            except Exception as exc:
                try:
                    from electrocalc.auth import sessions as sessions_module
                    is_session_error = isinstance(
                        exc, sessions_module.SessionError
                    )
                except Exception:
                    is_session_error = False
                if is_session_error:
                    log.warning(f"نشست نامعتبر شد — اخراج: {exc}")
                    self._kick_session(str(exc))
                else:
                    log.error(f"خطا در چک فعال بودن: {exc}")
                return

            if fresh is None:
                return

            try:
                from electrocalc.auth import permissions as perms_module
                old_sig = (
                    str(self.current_user.get("permissions_version", "")),
                    tuple(sorted(
                        self.current_user.get("permissions_effective")
                        or perms_module.get_effective_permissions(
                            self.current_user
                        )
                    )),
                )
                new_sig = (
                    str(fresh.get("permissions_version", "")),
                    tuple(sorted(
                        fresh.get("permissions_effective")
                        or perms_module.get_effective_permissions(fresh)
                    )),
                )
            except Exception:
                old_sig = new_sig = None

            self.current_user = fresh
            try:
                from electrocalc.auth import security as security_module
                security_module.set_actor(fresh)
            except Exception:
                pass

            if old_sig is not None and new_sig is not None \
                    and old_sig != new_sig:
                log.info("مجوزهای کاربر تغییر کرد؛ بازسازی رابط کاربری.")
                try:
                    self.reload_ui()
                except Exception as e:
                    log.error(f"خطا در بازسازی پس از تغییر مجوز: {e}")
                return

            if self._closing:
                return
            try:
                if self.root.winfo_exists():
                    self._check_job = self.root.after(30000, check)
            except Exception:
                self._check_job = None

        try:
            self._check_job = self.root.after(30000, check)
        except Exception:
            self._check_job = None

    def _kick_session(self, reason):
        """قطع دسترسی نشست جاری و بازگشت به صفحه ورود."""
        if self._closing:
            return
        self.locked_out = True
        try:
            messagebox.showerror("دسترسی قطع شد", reason)
        except Exception:
            pass
        self._shutdown()

    def _select_page(self, idx):
        if idx < 0 or idx >= len(self.pages) or idx == self.current_page:
            return

        if not self._built[idx]:
            self._build_tab(idx)

        if self.current_page >= 0:
            try:
                self.pages[self.current_page].pack_forget()
                self.sidebar_buttons[self.current_page].set_active(False)
            except Exception:
                pass

        try:
            self.pages[idx].pack(fill="both", expand=True)
            self.sidebar_buttons[idx].set_active(True)
            self._ensure_sidebar_visible(idx)
            self.current_page = idx
            title = self._tab_classes[idx][0]
            if self._page_title_label is not None:
                self._page_title_label.configure(text=f"میزکار  ›  {title}")
            if self._page_subtitle_label is not None:
                self._page_subtitle_label.configure(
                    text=f"مدیریت و مشاهدهٔ اطلاعات بخش {title}"
                )
        except Exception as e:
            log.error(f"خطا در نمایش صفحه {idx}: {e}")

    def _change_my_password(self):
        if not self.current_user:
            return
        from electrocalc.ui.change_password_dialog import ChangePasswordDialog
        dlg = ChangePasswordDialog(self.root, target_username=self.current_user["username"], need_old=True)
        self.root.wait_window(dlg.win)

    def _change_my_profile(self):
        if not self.current_user:
            return
        from electrocalc.ui.profile_dialog import ProfileDialog

        def refresh():
            from electrocalc.auth import users
            updated = dict(users.get_user(self.current_user["username"]))
            for key in ("session_token", "session_id", "platform",
                        "device_id"):
                if key in self.current_user:
                    updated[key] = self.current_user[key]
            self.current_user = updated
            self.reload_ui()

        dlg = ProfileDialog(self.root, username=self.current_user["username"], on_done=refresh)
        self.root.wait_window(dlg.win)

    def set_status(self, text):
        if self.status_var is not None:
            self.status_var.set(text)

    # ------------------------------------------------------------------
    # به‌روزرسانی نرم‌افزار (اختیاری، فقط در زمان بیکاری UI)
    # ------------------------------------------------------------------
    def _start_update_check(self):
        try:
            from electrocalc.core import updater
            if not updater.get_manifest_url():
                return
        except Exception as e:
            log.error(f"بررسی به‌روزرسانی غیرفعال شد: {e}")
            return
        self._schedule_update_check(12000)

    def _schedule_update_check(self, delay_ms):
        if self._closing:
            return
        self._cancel_job("_update_check_job")
        try:
            self._update_check_job = self.root.after(
                delay_ms, self._run_update_check
            )
        except Exception:
            self._update_check_job = None

    def _run_update_check(self):
        self._update_check_job = None
        if self._closing or self._update_check_running:
            return
        self._update_check_running = True
        self._ensure_update_poll()

        def worker():
            try:
                from electrocalc.core import updater
                info = updater.check_for_update()
                self._update_queue.put(("check_ok", info))
            except Exception as exc:
                self._update_queue.put(("check_error", str(exc)))

        threading.Thread(
            target=worker, daemon=True, name="update-check"
        ).start()
        self._schedule_update_check(
            int(getattr(C, "UPDATE_CHECK_INTERVAL_SECONDS", 6 * 60 * 60)) * 1000
        )

    def _ensure_update_poll(self):
        if self._closing or self._update_job is not None:
            return
        try:
            self._update_job = self.root.after(200, self._poll_update_queue)
        except Exception:
            self._update_job = None

    def _poll_update_queue(self):
        self._update_job = None
        if self._closing:
            return
        for _ in range(100):
            try:
                message = self._update_queue.get_nowait()
            except queue.Empty:
                break
            self._handle_update_message(message)

        if self._closing:
            return
        if (self._update_check_running or self._update_downloading
                or not self._update_queue.empty()):
            self._ensure_update_poll()

    def _handle_update_message(self, message):
        kind = message[0] if message else ""
        if kind == "check_ok":
            self._update_check_running = False
            info = message[1]
            if not info or self._closing:
                return
            version = str(info.get("version", "")).strip()
            if version and version != self._update_notified_version:
                self._update_notified_version = version
                self._update_info = info
                self._show_update_prompt(info)
        elif kind == "check_error":
            self._update_check_running = False
            log.info(f"بررسی به‌روزرسانی ناموفق بود: {message[1]}")
        elif kind == "progress":
            self._set_update_progress(message[1], message[2])
        elif kind == "download_done":
            self._update_downloading = False
            self._close_update_progress()
            if self._closing:
                return
            try:
                messagebox.showinfo(
                    "به‌روزرسانی آماده است",
                    "فایل به‌روزرسانی دانلود و بررسی شد.\n"
                    "برای اعمال، برنامه را ببندید و دوباره باز کنید.\n"
                    "در صورت بروز مشکل، نسخه قبلی به‌صورت خودکار بازگردانده می‌شود.",
                )
            except Exception:
                pass
        elif kind == "download_error":
            self._update_downloading = False
            self._close_update_progress()
            if self._closing:
                return
            try:
                messagebox.showerror(
                    "خطا در به‌روزرسانی",
                    "دانلود یا بررسی فایل به‌روزرسانی ناموفق بود.\n"
                    f"{message[1]}\n"
                    "برنامه فعلی بدون تغییر ادامه می‌دهد.",
                )
            except Exception:
                pass
        elif kind == "download_cancelled":
            self._update_downloading = False
            self._close_update_progress()

    def _show_update_prompt(self, info):
        if self._closing or self._update_downloading:
            return
        if self._update_dialog is not None:
            try:
                self._update_dialog.lift()
                self._update_dialog.focus_force()
            except Exception:
                pass
            return

        p = self.palette
        win = tk.Toplevel(self.root)
        self._update_dialog = win
        win.title("به‌روزرسانی جدید")
        win.configure(bg=p["bg"])
        win.transient(self.root)
        win.resizable(False, False)

        body = tk.Frame(win, bg=p["bg"])
        body.pack(fill="both", expand=True, padx=26, pady=22)

        tk.Label(
            body, text="یک نسخه جدید آماده است",
            bg=p["bg"], fg=p["text"],
            font=(self.font_family, 14, "bold"), anchor="e",
        ).pack(fill="x")
        new_version = str(info.get("version", "?"))
        tk.Label(
            body,
            text=f"نسخه فعلی: {C.APP_VERSION}    →    نسخه جدید: {new_version}",
            bg=p["bg"], fg=p["accent"],
            font=(self.font_family, 10, "bold"), anchor="e",
        ).pack(fill="x", pady=(8, 4))

        notes = str(info.get("notes") or "بدون توضیحات").strip()
        if len(notes) > 1200:
            notes = notes[:1200] + "…"
        tk.Label(
            body, text=notes,
            bg=p["bg"], fg=p["muted"], justify="right", anchor="e",
            wraplength=430, font=(self.font_family, 9),
        ).pack(fill="x", pady=(6, 14))

        buttons = tk.Frame(body, bg=p["bg"])
        buttons.pack(fill="x")

        def close_prompt():
            if self._update_dialog is win:
                self._update_dialog = None
            try:
                win.grab_release()
            except Exception:
                pass
            try:
                win.destroy()
            except Exception:
                pass

        def start_download():
            close_prompt()
            self._download_update(info)

        ttk.Button(
            buttons, text="دانلود و به‌روزرسانی", style="Accent.TButton",
            command=start_download,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            buttons, text="بعداً", command=close_prompt,
        ).pack(side="left")

        win.protocol("WM_DELETE_WINDOW", close_prompt)
        win.bind(
            "<Destroy>",
            lambda e: self._on_update_prompt_destroy(e, win),
            add="+",
        )
        win.bind("<Escape>", lambda e: close_prompt())
        try:
            win.update_idletasks()
            fit_dialog(win, 500, 300, self.root)
            win.grab_set()
        except Exception:
            pass

    def _on_update_prompt_destroy(self, event, win):
        if event.widget is not win:
            return
        if self._update_dialog is win:
            self._update_dialog = None
        try:
            win.grab_release()
        except Exception:
            pass

    def _download_update(self, info):
        if self._closing or self._update_downloading:
            return
        self._update_downloading = True
        self._update_cancel = threading.Event()
        cancel_event = self._update_cancel
        self._build_update_progress(info)
        self._ensure_update_poll()

        def report(percent, text):
            self._update_queue.put(("progress", percent, text))

        def worker():
            try:
                from electrocalc.core import updater
                updater.prepare_update(
                    info,
                    progress_cb=report,
                    cancel_event=cancel_event,
                )
                self._update_queue.put(("download_done",))
            except Exception as exc:
                name = exc.__class__.__name__
                if name == "UpdateCancelled":
                    self._update_queue.put(("download_cancelled",))
                else:
                    self._update_queue.put(("download_error", str(exc)))

        threading.Thread(
            target=worker, daemon=True, name="update-download"
        ).start()

    def _build_update_progress(self, info):
        self._close_update_progress()
        p = self.palette
        win = tk.Toplevel(self.root)
        self._update_progress_win = win
        win.title("دانلود به‌روزرسانی")
        win.configure(bg=p["bg"])
        win.transient(self.root)
        win.resizable(False, False)

        frame = tk.Frame(win, bg=p["bg"])
        frame.pack(fill="both", expand=True, padx=26, pady=22)

        tk.Label(
            frame,
            text=f"دریافت نسخه {info.get('version', '')}",
            bg=p["bg"], fg=p["text"],
            font=(self.font_family, 12, "bold"), anchor="e",
        ).pack(fill="x")

        label = tk.Label(
            frame, text="در حال آماده‌سازی…",
            bg=p["bg"], fg=p["muted"],
            font=(self.font_family, 9), anchor="e",
        )
        label.pack(fill="x", pady=(6, 10))
        self._update_progress_label = label

        try:
            style = ttk.Style(self.root)
            style.configure(
                "Update.Horizontal.TProgressbar",
                troughcolor=p["border"],
                background=p["accent"],
                bordercolor=p["border"],
                lightcolor=p["accent"],
                darkcolor=p["accent"],
            )
        except Exception:
            pass

        bar = ttk.Progressbar(
            frame, mode="determinate", maximum=100,
            style="Update.Horizontal.TProgressbar",
        )
        bar.pack(fill="x")
        self._update_progress_bar = bar

        def cancel_download():
            self._update_cancel.set()
            try:
                label.configure(text="در حال لغو…")
            except Exception:
                pass

        ttk.Button(
            frame, text="لغو", command=cancel_download,
        ).pack(anchor="e", pady=(14, 0))

        win.protocol("WM_DELETE_WINDOW", cancel_download)
        win.bind(
            "<Destroy>",
            lambda e: self._on_update_progress_destroy(e, win),
            add="+",
        )
        try:
            win.update_idletasks()
            fit_dialog(win, 480, 210, self.root)
        except Exception:
            pass

    def _on_update_progress_destroy(self, event, win):
        if event.widget is not win:
            return
        if self._update_progress_win is win:
            self._update_progress_win = None
            self._update_progress_bar = None
            self._update_progress_label = None

    def _set_update_progress(self, percent, text):
        bar = self._update_progress_bar
        label = self._update_progress_label
        try:
            if bar is not None and bar.winfo_exists():
                value = 0 if percent is None else max(0, min(100, float(percent)))
                bar.configure(value=value)
            if label is not None and label.winfo_exists():
                label.configure(text=text or "در حال دانلود…")
        except Exception:
            pass

    def _close_update_progress(self):
        win = self._update_progress_win
        self._update_progress_win = None
        self._update_progress_bar = None
        self._update_progress_label = None
        if win is None:
            return
        try:
            win.destroy()
        except Exception:
            pass

    def _close_update_prompt(self):
        win = self._update_dialog
        self._update_dialog = None
        if win is None:
            return
        try:
            win.grab_release()
        except Exception:
            pass
        try:
            win.destroy()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # چرخه عمر
    # ------------------------------------------------------------------
    def _shutdown(self):
        """بستن تضمینی جلسه، تایمرها و همه after-jobهای برنامه."""
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self._closing = True
        self._update_cancel.set()

        for attr in (
            "_check_job", "_timer_job", "_lock_job", "_notif_job",
            "_update_job", "_update_check_job", "_bg_flush_job",
        ):
            self._cancel_job(attr)

        # متوقف‌سازی پردازش پس‌زمینه و بستن اتصالات دیتابیس
        try:
            if getattr(self, "bg_processor", None) is not None:
                self.bg_processor.stop(wait=True, timeout=3.0)
        except Exception:
            pass
        try:
            close_all_connections()
        except Exception:
            pass

        self._close_update_prompt()
        self._close_update_progress()

        if getattr(self, "_session_id", None):
            self._end_session()

        try:
            cancel_all_after()
        except Exception:
            pass

        for sequence in self._auto_lock_bindings:
            try:
                self.root.unbind_all(sequence)
            except Exception:
                pass
        self._auto_lock_bindings = []

        try:
            self.root.destroy()
        except Exception:
            pass

        try:
            from electrocalc.auth import security as security_module
            security_module.clear_actor()
        except Exception:
            pass

    def on_close(self):
        if self._shutdown_done:
            return
        log.info("برنامه در حال بسته شدن است.")

        if self.current_user:
            token = self.current_user.get("session_token")
            logged_out = False
            if token:
                try:
                    from electrocalc.auth import sessions as sessions_module
                    logged_out = sessions_module.logout(
                        token, self.current_user.get("username"),
                        platform="windows",
                    )
                except Exception:
                    logged_out = False
            if not logged_out:
                try:
                    from electrocalc.core import audit as audit_module
                    audit_module.log_action(
                        username=self.current_user["username"],
                        action="logout",
                        description="خروج از سیستم",
                    )
                except Exception:
                    pass

        self._shutdown()