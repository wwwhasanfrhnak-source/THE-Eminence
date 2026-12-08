"""پنجره جستجوی سراسری — Ctrl+K."""

import tkinter as tk
from tkinter import ttk
from tkinter import StringVar
from pathlib import Path
from PIL import Image, ImageSequence

from electrocalc.core import search as search_module
from electrocalc.ui.font_system import fa
from electrocalc.ui.design_system import (
    ACTION_ICONS, cancel_all_after, fit_dialog, install_safe_after, load_icon,
)
from electrocalc.utils.paths import get_asset_path
from electrocalc.ui.premium_components import harmonize_dialog
from electrocalc.ui.zoom import photo_image


class SearchDialog:
    """پنجره جستجو با نتایج زنده."""

    HINT_GIF = "Searching_20261113211851.gif"
    HINT_FRAME_DELAY = 80

    def __init__(self, parent, palette, app):
        install_safe_after()
        self.parent = parent
        self.palette = palette
        self.app = app
        self.win = None
        self._job = None
        self._icon_frames = []
        self._icon_index = 0
        self._anim_job = None
        self._hint_icon = None

    def show(self):
        if self.win and self.win.winfo_exists():
            self.win.lift()
            self.win.focus_set()
            return

        p = self.palette
        self.win = tk.Toplevel(self.parent)
        self.win.title("جستجوی سراسری")
        self.win.configure(bg=p["bg"])
        self.win.transient(self.parent)
        self.win.grab_set()

        fit_dialog(self.win, 700, 600, self.parent)

        # ===== هدر =====
        tk.Label(self.win, text="🔎  جستجوی سراسری",
                 font=fa(16, "bold"),
                 bg=p["bg"], fg=p["h_start"]).pack(pady=(20, 5))

        tk.Label(self.win,
                 text="در پروژه‌ها، کاربران، گزارش‌ها، هزینه‌ها، پیام‌ها و همه جا",
                 font=fa(9, "regular"),
                 bg=p["bg"], fg=p["muted"]).pack(pady=(0, 15))

        # ===== کادر جستجو =====
        search_frame = tk.Frame(self.win, bg=p["bg"])
        search_frame.pack(fill="x", padx=30, pady=(0, 15))

        entry_frame = tk.Frame(search_frame, bg=p["border"], padx=2, pady=2)
        entry_frame.pack(fill="x")

        self.query_var = StringVar()
        self.entry = tk.Entry(entry_frame, textvariable=self.query_var,
                                font=fa(13, "regular"),
                                bg=p["card"], fg=p["text"],
                                insertbackground=p["text"],
                                relief="flat", bd=0)
        self.entry.pack(side="right", fill="x", expand=True,
                         padx=12, pady=10)
        self.entry.focus_set()

        self.query_var.trace_add("write", lambda *a: self._schedule_search())

        # ===== نتایج =====
        results_frame = tk.Frame(self.win, bg=p["bg"])
        results_frame.pack(fill="both", expand=True, padx=30, pady=(0, 15))

        self.canvas = tk.Canvas(results_frame, bg=p["bg"],
                                  highlightthickness=0)
        sb = ttk.Scrollbar(results_frame, orient="vertical",
                            command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="left", fill="y")
        self.canvas.pack(side="right", fill="both", expand=True)

        self.results_inner = tk.Frame(self.canvas, bg=p["bg"])
        win_id = self.canvas.create_window((0, 0), window=self.results_inner,
                                             anchor="nw")

        def on_config(e):
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))

        def on_canvas_config(e):
            self.canvas.itemconfig(win_id, width=e.width)

        self.results_inner.bind("<Configure>", on_config)
        self.canvas.bind("<Configure>", on_canvas_config)

        def on_wheel(e):
            try:
                self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
            except Exception:
                pass

        self.canvas.bind("<MouseWheel>", on_wheel)

        # ===== راهنما پایین =====
        tk.Label(self.win,
                 text="💡 حداقل ۲ کاراکتر بنویس  |  Enter روی نتیجه = رفتن به تب  |  Esc = بستن",
                 font=fa(8, "regular"),
                 bg=p["bg"], fg=p["muted"]).pack(pady=(0, 10))

        self.win.bind("<Escape>", lambda e: self._on_close())
        self.win.protocol("WM_DELETE_WINDOW", self._on_close)
        harmonize_dialog(self.win, self.palette)

        # نمایش اولیه
        self._show_hint()

    def _on_close(self):
        if self.win is None:
            return
        win = self.win
        self._stop_hint_anim()
        self._job = None
        try:
            cancel_all_after(win)
        except Exception:
            pass
        self.win = None
        try:
            if win.winfo_exists():
                win.grab_release()
                win.destroy()
        except tk.TclError:
            pass

    def _load_hint_frames(self):
        """فریم‌های آیکون راهنما را یک‌بار می‌خواند (GIF سنگین است)."""
        if self._icon_frames:
            return
        gif_path = Path(get_asset_path(self.HINT_GIF))
        if not gif_path.exists():
            return
        try:
            with Image.open(gif_path) as img:
                for frame in ImageSequence.Iterator(img):
                    frame_img = frame.convert("RGBA").resize(
                        (48, 48), Image.LANCZOS)
                    self._icon_frames.append(photo_image(frame_img))
        except Exception:
            self._icon_frames = []

    def _stop_hint_anim(self):
        if self._anim_job is not None:
            try:
                if self.win is not None and self.win.winfo_exists():
                    self.win.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        self._hint_icon = None

    def _show_hint(self):
        p = self.palette
        self._stop_hint_anim()
        for w in self.results_inner.winfo_children():
            w.destroy()

        hint_frame = tk.Frame(self.results_inner, bg=p["bg"])
        hint_frame.pack(pady=40)

        self._load_hint_frames()
        if self._icon_frames:
            self._hint_icon = tk.Label(hint_frame, bg=p["bg"])
            self._hint_icon.pack(side="right", padx=(10, 0))
            self._icon_index = 0
            self._animate_hint()

        tk.Label(hint_frame,
                 text="شروع به تایپ کن...",
                 font=fa(12, "regular"),
                 bg=p["bg"], fg=p["muted"]).pack(side="right")

    def _animate_hint(self):
        icon = self._hint_icon
        if (
            not self._icon_frames
            or icon is None
            or self.win is None
            or not self.win.winfo_exists()
        ):
            self._anim_job = None
            return
        try:
            if not icon.winfo_exists():
                self._anim_job = None
                return
            icon.configure(image=self._icon_frames[self._icon_index])
            self._icon_index = (self._icon_index + 1) % len(self._icon_frames)
            self._anim_job = self.win.after(
                self.HINT_FRAME_DELAY, self._animate_hint)
        except tk.TclError:
            self._anim_job = None

    def _schedule_search(self):
        if self.win is None or not self.win.winfo_exists():
            return
        if self._job:
            try:
                self.win.after_cancel(self._job)
            except Exception:
                pass
        # زمان انتظار از 250 به 100 کاهش یافت تا جستجو سریع‌تر انجام شود
        self._job = self.win.after(100, self._do_search)

    def _do_search(self):
        query = self.query_var.get().strip()
        p = self.palette

        self._stop_hint_anim()

        for w in self.results_inner.winfo_children():
            w.destroy()

        if len(query) < 2:
            self._show_hint()
            return

        try:
            results = search_module.search_all(query)
        except Exception as e:
            tk.Label(self.results_inner,
                     text=f"خطا: {e}",
                     font=fa(10, "regular"),
                     bg=p["bg"], fg=p["danger"],
                     pady=20).pack()
            return

        if not results:
            empty = tk.Frame(self.results_inner, bg=p["bg"])
            empty.pack(pady=35)
            image = load_icon(ACTION_ICONS["not_found"], (96, 96))
            if image is not None:
                icon_label = tk.Label(empty, image=image, bg=p["bg"])
                icon_label.image = image
                icon_label.pack()
            tk.Label(empty,
                     text=f"نتیجه‌ای برای «{query}» پیدا نشد",
                     font=fa(11, "regular"),
                     bg=p["bg"], fg=p["muted"]).pack(pady=(10, 0))
            return

        total = sum(len(v) for v in results.values())
        tk.Label(self.results_inner,
                 text=f"✅  {total} نتیجه در {len(results)} دسته",
                 font=fa(10, "semibold"),
                 bg=p["bg"], fg=p["success"],
                 anchor="e").pack(anchor="e", pady=(0, 10), padx=5)

        for category, items in results.items():
            self._add_category(category, items, p)

    def _add_category(self, category, items, p):
        cat_frame = tk.Frame(self.results_inner, bg=p["bg"])
        cat_frame.pack(fill="x", pady=(10, 4))
        tk.Label(cat_frame, text=f"{category}  ({len(items)})",
                 font=fa(11, "semibold"),
                 bg=p["bg"], fg=p["accent"],
                 anchor="e").pack(anchor="e", padx=5)
        tk.Frame(self.results_inner, bg=p["border"], height=1).pack(
            fill="x", padx=5, pady=(0, 6))
        for item in items:
            self._add_result_row(item, category, p)

    def _add_result_row(self, item, category, p):
        row = tk.Frame(self.results_inner, bg=p["card"],
                        cursor="hand2",
                        highlightbackground=p["border"],
                        highlightthickness=1)
        row.pack(fill="x", padx=5, pady=2)
        body = tk.Frame(row, bg=p["card"])
        body.pack(fill="both", expand=True, padx=12, pady=8)
        tk.Label(body, text=item["title"],
                 font=fa(10, "semibold"),
                 bg=p["card"], fg=p["text"],
                 anchor="e").pack(anchor="e", fill="x")
        if item["subtitle"]:
            tk.Label(body, text=item["subtitle"],
                     font=fa(8, "regular"),
                     bg=p["card"], fg=p["muted"],
                     anchor="e").pack(anchor="e", fill="x")

        def on_click(e):
            self._go_to(category, item)

        def on_enter(e):
            row.config(bg=p["bg"])
            body.config(bg=p["bg"])
            for w in body.winfo_children():
                w.config(bg=p["bg"])

        def on_leave(e):
            row.config(bg=p["card"])
            body.config(bg=p["card"])
            for w in body.winfo_children():
                w.config(bg=p["card"])

        for w in (row, body):
            w.bind("<Button-1>", on_click)
            w.bind("<Enter>", on_enter)
            w.bind("<Leave>", on_leave)

    def _go_to(self, category, item):
        tab_map = {
            "📁 پروژه‌ها": "پروژه‌ها",
            "👥 کاربران": "کاربران",
            "📝 گزارش‌ها": "گزارش‌ها",
            "💰 هزینه‌ها": "هزینه‌ها",
            "🔧 مصالح": "مصالح",
            "💬 پیام‌ها": "پیام‌ها",
            "📎 فایل‌ها": "فایل‌ها",
            "⏰ ساعات کار": "ساعات کار",
        }
        tab_name = tab_map.get(category)
        if tab_name:
            self.app._goto_tab_by_name(tab_name)
        self._on_close()