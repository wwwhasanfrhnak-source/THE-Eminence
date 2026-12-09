"""قاب پایه قابل اسکرول — با اعمال زنده سرعت و حالت."""

import tkinter as tk
import weakref
from tkinter import ttk


SCROLL_ALWAYS = "always"
SCROLL_HIDDEN = "hidden"
SCROLL_THIN = "thin"
SCROLL_SMART = "smart"
SCROLL_TOUCH = "touch"


# ⭐ متغیرهای سراسری — برای اعمال زنده
_current_speed = 0.5
_current_mode = "always"

# قاب‌های اسکرول فعال و ریشه‌هایی که شنونده‌ی چرخ ماوس دارند
_FRAMES = weakref.WeakSet()
_DISPATCHER_ROOTS = weakref.WeakSet()

# ویجت‌هایی که خودشان با چرخ ماوس اسکرول می‌شوند
_NATIVE_SCROLL = {"Text", "Listbox", "Treeview"}


def _dispatch_wheel(event):
    """چرخ ماوس را به قاب اسکرولی که زیر نشانگر است می‌رساند."""
    current = getattr(event, "widget", None)
    if current is None:
        return
    while current is not None:
        try:
            if current.winfo_class() in _NATIVE_SCROLL:
                return
        except tk.TclError:
            return
        if getattr(current, "_ec_wheel_consumer", False):
            return
        if current in _FRAMES:
            current._on_mousewheel(event)
            return
        current = getattr(current, "master", None)


def _load_from_db():
    """خوندن از پایگاه داده یه بار."""
    global _current_speed, _current_mode
    try:
        from electrocalc.core import settings as st
        _current_speed = max(0.05, min(2.0,
                                        float(st.get_setting("scroll_speed", "0.5"))))
        _current_mode = st.get_setting("scroll_mode", SCROLL_ALWAYS)
    except Exception:
        pass


def get_scroll_mode():
    global _current_mode
    _load_from_db()
    return _current_mode


def get_scroll_speed():
    global _current_speed
    _load_from_db()
    return _current_speed


def set_scroll_speed(value):
    """از تنظیمات صدا زده می‌شه — زنده اعمال می‌شه."""
    global _current_speed
    try:
        _current_speed = max(0.05, min(2.0, float(value)))
    except Exception:
        pass


def set_scroll_mode(value):
    """از تنظیمات صدا زده می‌شه."""
    global _current_mode
    _current_mode = value


class ScrollableFrame(ttk.Frame):
    def __init__(self, parent, padding=20, bg=None):
        super().__init__(parent)
        self._pad = padding
        self._bg = bg
        self._mode = get_scroll_mode()
        self._scrollbar = None
        self._drag_data = {"y": 0, "x": 0, "scrolling": False}
        self._initial_view_done = False
        self._pending_units = 0.0
        self._scroll_flush_job = None
        self._install_dispatcher()
        self._build_scrollable()
        _FRAMES.add(self)
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _install_dispatcher(self):
        root = self.winfo_toplevel()
        if root in _DISPATCHER_ROOTS:
            return
        _DISPATCHER_ROOTS.add(root)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            try:
                root.bind_all(sequence, _dispatch_wheel, add="+")
            except tk.TclError:
                _DISPATCHER_ROOTS.discard(root)
                return
        root.bind("<Destroy>", lambda e: _DISPATCHER_ROOTS.discard(root), add="+")

    def _on_destroy(self, event):
        if event.widget is self:
            _FRAMES.discard(self)
            self._cancel_scroll_flush()

    def _queue_scroll_units(self, units):
        """تجمیع واحدهای اسکرول و اعمال یک‌جا در هر پنجره زمانی.

        رویدادهای چرخ ماوس/درگ در اسکرول تند بسیار پرحجم‌اند؛ اعمال هر
        رویداد جداگانه باعث repaintهای پیاپی و به‌هم‌ریختگی موقت
        می‌شد. اینجا دلتای رویدادها جمع و حداکثر هر ~۱۲ms یک‌بار اعمال
        می‌شود — معادل یک repaint در هر فریم.
        """
        try:
            self._pending_units += float(units)
        except (TypeError, ValueError):
            return
        if self._scroll_flush_job is None:
            try:
                self._scroll_flush_job = self.after(12, self._flush_scroll)
            except tk.TclError:
                self._scroll_flush_job = None

    def _flush_scroll(self):
        self._scroll_flush_job = None
        try:
            total = self._pending_units
            self._pending_units = 0.0
            if not total or not self.winfo_exists():
                return
            step = int(round(total))
            if step:
                self.canvas.yview_scroll(step, "units")
        except tk.TclError:
            pass
        except Exception:
            pass

    def _cancel_scroll_flush(self):
        job = self._scroll_flush_job
        self._scroll_flush_job = None
        self._pending_units = 0.0
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass

    def _build_scrollable(self):
        try:
            from electrocalc.config import constants as C
            page_bg = C.COLOR_BG
        except Exception:
            page_bg = "#F4F6FB"
        surface_bg = self._bg or page_bg

        container = tk.Frame(self, bg=surface_bg)
        container.pack(fill="both", expand=True)

        canvas_kw = {"highlightthickness": 0, "borderwidth": 0,
                     "bg": surface_bg}
        self.canvas = tk.Canvas(container, **canvas_kw)

        if self._mode == SCROLL_ALWAYS:
            self._scrollbar = ttk.Scrollbar(container, orient="vertical",
                                              command=self.canvas.yview)
            self._scrollbar.pack(side="left", fill="y")
            self.canvas.configure(yscrollcommand=self._scrollbar.set)

        elif self._mode == SCROLL_THIN:
            self._scrollbar = tk.Scrollbar(
                container, orient="vertical",
                command=self.canvas.yview,
                width=6, troughcolor=surface_bg,
                bg="#9ca3af", activebackground="#6b7280",
                borderwidth=0, highlightthickness=0, relief="flat",
            )
            self._scrollbar.pack(side="left", fill="y")
            self.canvas.configure(yscrollcommand=self._scrollbar.set)

        elif self._mode == SCROLL_SMART:
            self._scrollbar = ttk.Scrollbar(container, orient="vertical",
                                              command=self.canvas.yview)
            self.canvas.configure(yscrollcommand=self._smart_yscroll)
            self.canvas.bind("<Enter>", self._smart_show)
            self.canvas.bind("<Leave>", self._smart_hide)

        elif self._mode == SCROLL_TOUCH:
            self._scrollbar = ttk.Scrollbar(container, orient="vertical",
                                              command=self.canvas.yview)
            style = ttk.Style()
            style.configure("Touch.Vertical.TScrollbar",
                             width=28, arrowsize=22)
            self._scrollbar.configure(style="Touch.Vertical.TScrollbar")
            self._scrollbar.pack(side="left", fill="y")
            self.canvas.configure(yscrollcommand=self._scrollbar.set)

        self.canvas.pack(side="right", fill="both", expand=True)

        if self._bg:
            self.inner = tk.Frame(self.canvas, padx=self._pad, pady=self._pad,
                                   bg=self._bg)
        else:
            self.inner = ttk.Frame(self.canvas, padding=self._pad,
                                    style="Page.TFrame")

        self.canvas_window = self.canvas.create_window(
            (0, 0), window=self.inner, anchor="nw")

        self.inner.bind("<Configure>", self._on_inner_config)
        self.canvas.bind("<Configure>", self._on_canvas_config)
        self.after(60, self._reset_initial_view)

        if self._mode == SCROLL_TOUCH:
            self._bind_touch(self.canvas)
            self._bind_touch(self.inner)

    def _reset_initial_view(self):
        """تب تازه‌ساخته‌شده همیشه از بالای محتوا باز شود."""
        if self._initial_view_done:
            return
        self._initial_view_done = True
        try:
            self.canvas.yview_moveto(0)
        except tk.TclError:
            pass

    def _on_mousewheel(self, event):
        try:
            if not self.winfo_ismapped():
                return

            speed = _current_speed

            delta = event.delta if hasattr(event, "delta") else 0
            if event.num == 4:
                delta = 120
            elif event.num == 5:
                delta = -120

            step_float = -1 * (delta / 120) * speed
            self._queue_scroll_units(step_float)
        except Exception:
            pass

    def _bind_touch(self, widget):
        widget.bind("<Button-1>", self._on_touch_start, add="+")
        widget.bind("<B1-Motion>", self._on_touch_move, add="+")
        widget.bind("<ButtonRelease-1>", self._on_touch_end, add="+")

    def _on_touch_start(self, event):
        self._drag_data["x"] = event.x_root
        self._drag_data["y"] = event.y_root
        self._drag_data["scrolling"] = False

    def _on_touch_move(self, event):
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
            speed = _current_speed
            self._queue_scroll_units(-1 * dy * speed * 0.5)
        except Exception:
            pass

        self._drag_data["y"] = event.y_root
        self._drag_data["x"] = event.x_root

    def _on_touch_end(self, event):
        self._drag_data["scrolling"] = False

    def _smart_yscroll(self, first, last):
        if self._scrollbar:
            self._scrollbar.set(first, last)
        try:
            if float(first) <= 0 and float(last) >= 1:
                if self._scrollbar and self._scrollbar.winfo_ismapped():
                    self._scrollbar.pack_forget()
            else:
                if (self._scrollbar and
                        not self._scrollbar.winfo_ismapped()):
                    self._scrollbar.pack(side="left", fill="y",
                                          before=self.canvas)
        except Exception:
            pass

    def _smart_show(self, e=None):
        try:
            if self._scrollbar and not self._scrollbar.winfo_ismapped():
                self._scrollbar.pack(side="left", fill="y", before=self.canvas)
        except Exception:
            pass

    def _smart_hide(self, e=None):
        try:
            if self._scrollbar:
                first, last = self.canvas.yview()
                if float(first) <= 0 and float(last) >= 1:
                    self._scrollbar.pack_forget()
        except Exception:
            pass

    def _on_inner_config(self, event):
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        except Exception:
            pass

    def _on_canvas_config(self, event):
        try:
            self.canvas.itemconfig(self.canvas_window, width=event.width)
        except Exception:
            pass