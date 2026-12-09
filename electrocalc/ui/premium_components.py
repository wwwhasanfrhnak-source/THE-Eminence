"""Reusable presentation components for the premium ElectroCalc workspace.

The module is deliberately display-only.  It never reads or writes business
data; callers pass values obtained from the existing core modules.  Existing
icon buttons remain untouched: pages and cards simply provide a calmer surface
around them.
"""

import math
import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from electrocalc.ui.ctk_ui import CARD_RADIUS, is_dark, mix, soft_tint
from electrocalc.ui.design_system import (
    SafeAfter, install_safe_after, window_frame, work_area,
)
from electrocalc.ui.font_system import fa, mono

SPACE = {"xs": 4, "sm": 8, "md": 14, "lg": 20, "xl": 28}
RADIUS = {"sm": 8, "md": 12, "lg": 18}


def family_of(palette):
    return palette.get("font_family") or "Vazirmatn"


def compact_number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "—"
    sign = "-" if value < 0 else ""
    value = abs(value)
    if value >= 1_000_000_000:
        return f"{sign}{value / 1_000_000_000:.1f}B"
    if value >= 1_000_000:
        return f"{sign}{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{sign}{value / 1_000:.0f}K"
    return f"{sign}{value:,.0f}"


def money_text(value, unit="تومان"):
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 0.0
    if not math.isfinite(value):
        value = 0.0
    text = f"{value:,.0f}"
    if text == "-0":
        text = "0"
    return f"{text} {unit}".strip() if unit else text


def _kpi_value_font(value):
    """مقادیر پولی (دارای واحد تومان) با Vazirmatn SemiBold، بقیه Mono Bold."""
    size = KpiCard._value_size(value)
    if "تومان" in str(value):
        return fa(size, "semibold")
    return mono(size, "bold")


def _lighten_or_darken(color, palette, amount=0.15):
    target = palette["text"] if is_dark(palette["bg"]) else "#000000"
    return mix(color, target, amount)


class PageHeader(tk.Frame):
    """Page title on the right, optional action strip on the left."""

    def __init__(self, parent, palette, title, subtitle="", eyebrow=""):
        super().__init__(parent, bg=palette["bg"])
        self.palette = palette
        self.family = family_of(palette)
        self.actions = tk.Frame(self, bg=palette["bg"])
        self.actions.pack(side="left", anchor="n", pady=(2, 0))

        text = tk.Frame(self, bg=palette["bg"])
        text.pack(side="right", fill="x", expand=True)
        if eyebrow:
            tk.Label(text, text=eyebrow, bg=palette["bg"],
                     fg=palette["accent"], anchor="e",
                     font=fa(8, "semibold")).pack(anchor="e")
        tk.Label(text, text=title, bg=palette["bg"], fg=palette["text"],
                 anchor="e", font=fa(19, "bold")).pack(
            anchor="e", pady=(2 if eyebrow else 0, 0))
        if subtitle:
            tk.Label(text, text=subtitle, bg=palette["bg"],
                     fg=palette["muted"], anchor="e",
                     font=fa(9, "regular")).pack(anchor="e", pady=(4, 0))


class SurfaceCard(ctk.CTkFrame):
    """A rounded, bordered surface with an optional heading."""

    def __init__(self, parent, palette, title="", subtitle="", icon="",
                 height=None, padding=16, **kwargs):
        kwargs.setdefault("fg_color", palette["card"])
        kwargs.setdefault("corner_radius", RADIUS["lg"])
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("border_color", palette["border"])
        if height is not None:
            kwargs["height"] = height
        super().__init__(parent, **kwargs)
        self.palette = palette
        self.family = family_of(palette)
        if height is not None:
            self.pack_propagate(False)

        self.header = tk.Frame(self, bg=palette["card"])
        self.header.pack(fill="x", padx=padding, pady=(padding, 0))
        self.header_actions = tk.Frame(self.header, bg=palette["card"])
        self.header_actions.pack(side="left", anchor="n")
        if title or subtitle:
            title_box = tk.Frame(self.header, bg=palette["card"])
            title_box.pack(side="right", fill="x", expand=True)
            title_row = tk.Frame(title_box, bg=palette["card"])
            title_row.pack(anchor="e", fill="x")
            tk.Label(title_row, text=title, bg=palette["card"],
                     fg=palette["text"], anchor="e",
                     font=fa(12, "semibold")).pack(side="right")
            if icon:
                tk.Label(title_row, text=icon, bg=palette["card"],
                         fg=palette["accent"],
                         font=("Segoe UI Emoji", 13)).pack(
                    side="right", padx=(0, 8))
            if subtitle:
                tk.Label(title_box, text=subtitle, bg=palette["card"],
                         fg=palette["muted"], anchor="e",
                         font=fa(8, "regular")).pack(anchor="e", pady=(3, 0))
        elif icon:
            tk.Label(self.header, text=icon, bg=palette["card"],
                     fg=palette["accent"],
                     font=("Segoe UI Emoji", 13)).pack(side="right")

        self.body = tk.Frame(self, bg=palette["card"])
        self.body.pack(fill="both", expand=True, padx=padding,
                       pady=(10 if title or subtitle else 4, padding))


class SegmentedControl(tk.Frame):
    """Pill-style period filter with the same values/commands as before.

    وقتی گزینه‌ها از عرض موجود بیشتر شوند، نوار به‌صورت افقی اسکرول
    می‌شود: چرخ ماوس (و Shift+چرخ) سریع و با سرعت قابل‌تنظیم کاربر جابه‌جا
    می‌کند، دکمه‌های فلش صفحه‌بندی می‌کنند و گزینهٔ انتخاب‌شده همیشه در
    محدودهٔ دید می‌ماند. اسکرول فقط روی خود نوار اثر دارد.
    """

    _MAX_VIEW_WIDTH = 620
    _WHEEL_STEP = 60  # پیکسل در هر «نهچ» چرخ در سرعت اسکرول ۱٫۰

    def __init__(self, parent, palette, options, value, command):
        super().__init__(parent, bg=palette.get("surface_alt", palette["bg"]),
                         padx=3, pady=3)
        self.palette = palette
        self.command = command
        self.value = value
        self.buttons = {}
        self._items = {}
        self._ec_wheel_consumer = True
        self.family = family_of(palette)

        bg = palette.get("surface_alt", palette["bg"])

        # ── دکمه‌های فلش ──
        arrow_kw = dict(
            width=3, bd=0, highlightthickness=0, cursor="hand2",
            bg=bg, fg=palette["muted"], activebackground=bg,
            activeforeground=palette["text"], font=fa(11, "bold"),
        )
        self._right_arrow = tk.Label(self, text="›", **arrow_kw)
        self._right_arrow.bind("<Button-1>", lambda e: self._scroll_by(160))
        self._right_arrow.pack(side="right", padx=(2, 0))
        self._left_arrow = tk.Label(self, text="‹", **arrow_kw)
        self._left_arrow.bind("<Button-1>", lambda e: self._scroll_by(-160))
        self._left_arrow.pack(side="left", padx=(0, 2))

        # ──  دید + محتوای افقی ──
        self.canvas = tk.Canvas(
            self, width=200, height=34, highlightthickness=0, bd=0, bg=bg)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.canvas.pack(side="left", fill="y")
        self._canvas_win = self.canvas.create_window(
            (0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner_config)
        self.canvas.bind("<Configure>", self._on_canvas_config)
        self.canvas.configure(xscrollincrement=1)

        for key, label in options:
            button = tk.Label(self.inner, text=label, padx=13, pady=6,
                              cursor="hand2", font=fa(9, "semibold"),
                              bd=0, highlightthickness=0)
            button.pack(side="right", padx=1)
            button.bind("<Button-1>",
                        lambda e, k=key: self.select(k, notify=True))
            self.buttons[key] = button

        self.select(value, notify=False)
        self._bind_wheel(self)
        self._bind_wheel(self.canvas)
        self._bind_wheel(self.inner)
        for button in self.buttons.values():
            self._bind_wheel(button)
        self._bind_wheel(self._right_arrow)
        self._bind_wheel(self._left_arrow)
        self.after_idle(self._fit_view)
        self.bind("<Map>", lambda e: self.after_idle(self._fit_view), add="+")

    # ── چیدمان و نمایش ─────────────────────────────────────────

    def _bind_wheel(self, widget):
        for seq in ("<MouseWheel>", "<Shift-MouseWheel>",
                    "<Button-4>", "<Button-5>"):
            try:
                widget.bind(seq, self._on_wheel, add="+")
            except tk.TclError:
                pass

    def _fit_view(self):
        """عرض کادر را به محتوا محدود و در صورت سرریز فلش‌ها را فعال می‌کند."""
        try:
            self.update_idletasks()
            region = self.canvas.bbox("all")
            content_w = (region[2] - region[0]) if region else 0
            view_w = min(content_w, self._MAX_VIEW_WIDTH)
            self.canvas.configure(width=max(1, view_w))
            self._sync_arrows()
            if self.canvas.winfo_width() >= 10:
                self._ensure_visible(self.value)
        except tk.TclError:
            pass

    def _sync_arrows(self):
        try:
            region = self.canvas.bbox("all")
            content_w = (region[2] - region[0]) if region else 0
            overflow = content_w > self.canvas.winfo_width() + 4
            for arrow in (self._right_arrow, self._left_arrow):
                if overflow and not arrow.winfo_ismapped():
                    arrow.pack()
                elif not overflow and arrow.winfo_ismapped():
                    arrow.pack_forget()
        except tk.TclError:
            pass

    def _on_inner_config(self, event):
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        except tk.TclError:
            pass

    def _on_canvas_config(self, event):
        try:
            self._sync_arrows()
        except tk.TclError:
            pass

    # ── اسکرول ─────────────────────────────────────────────────

    def _scroll_speed(self):
        try:
            from electrocalc.ui import scrollable_frame as _sf
            return float(getattr(_sf, "_current_speed", 0.5))
        except Exception:
            return 0.5

    def _on_wheel(self, event):
        try:
            if not self.winfo_ismapped():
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
            step = int(round(delta / 120.0 * self._scroll_speed()
                             * self._WHEEL_STEP))
            if step:
                self.canvas.xview_scroll(step, "units")
        except tk.TclError:
            pass
        except Exception:
            pass

    def _scroll_by(self, pixels):
        """جابه‌جایی نرم و صفحه‌ای با دکمه‌های فلش."""
        try:
            region = self.canvas.bbox("all")
            content_w = (region[2] - region[0]) if region else 0
            if content_w <= self.canvas.winfo_width() + 4:
                return
            f0, _f1 = self.canvas.xview()
            frac = pixels / max(1, content_w)
            steps = 6
            for i in range(1, steps + 1):
                self.after(
                    16 * i,
                    lambda i=i: self._move_to(f0 + frac * i / steps))
        except tk.TclError:
            pass
        except Exception:
            pass

    def _move_to(self, fraction):
        try:
            self.canvas.xview_moveto(max(0.0, min(1.0, fraction)))
        except tk.TclError:
            pass

    def _ensure_visible(self, key):
        """گزینهٔ انتخاب‌شده را داخل محدودهٔ دید نگه می‌دارد."""
        try:
            region = self.canvas.bbox("all")
            if not region:
                return
            content_w = region[2] - region[0]
            view_w = self.canvas.winfo_width()
            if view_w < 10:
                return
            if content_w <= view_w + 4:
                self.canvas.xview_moveto(0.0)
                return
            f0, f1 = self.canvas.xview()
            left = region[0] + f0 * content_w
            right = region[0] + f1 * content_w
            # مختصات دکمه داخل فضای اسکرول‌راه (canvas coords)
            button = self.buttons.get(key)
            if button is None:
                return
            bx0 = self.canvas.canvasx(button.winfo_rootx())
            bx1 = bx0 + button.winfo_width()
            if bx1 <= right - 6 and bx0 >= left + 6:
                return
            if bx1 > right - 6:
                target_right = bx1 + 10
                new_right = region[0] + target_right
                frac = (new_right - region[0]) / content_w - view_w / content_w
            else:
                frac = max(0.0, (bx0 - 10 - region[0]) / content_w)
            self.canvas.xview_moveto(max(0.0, min(1.0 - view_w / content_w,
                                                   frac)))
        except tk.TclError:
            pass
        except Exception:
            pass

    def select(self, key, notify=False):
        self.value = key
        for name, button in self.buttons.items():
            active = name == key
            button.configure(
                bg=self.palette["card"] if active else self.palette.get(
                    "surface_alt", self.palette["bg"]),
                fg=self.palette["text"] if active else self.palette["muted"],
            )
        self._ensure_visible(key)
        if notify and self.command:
            self.command(key)


class Sparkline(tk.Canvas):
    """Small area trend used inside KPI cards."""

    def __init__(self, parent, palette, accent, height=34):
        super().__init__(parent, height=height, bg=palette["card"],
                         highlightthickness=0, bd=0)
        self.palette = palette
        self.accent = accent
        self.values = []
        self.bind("<Configure>", lambda e: self._draw())

    def set_values(self, values):
        self.values = [float(v or 0) for v in (values or [])]
        self._draw()

    def _draw(self):
        self.delete("all")
        values = self.values
        width = max(self.winfo_width(), 40)
        height = max(self.winfo_height(), 20)
        if len(values) < 2 or not any(values):
            self.create_line(2, height - 3, width - 2, height - 3,
                             fill=self.palette["border"], width=1)
            return
        low, high = min(values), max(values)
        span = high - low or 1.0
        pad = 4
        points = []
        for index, value in enumerate(values):
            x = pad + (width - pad * 2) * index / (len(values) - 1)
            y = height - pad - (value - low) / span * (height - pad * 2)
            points.append((x, y))
        area = points + [(points[-1][0], height), (points[0][0], height)]
        self.create_polygon(
            [coord for point in area for coord in point],
            fill=soft_tint(self.accent, self.palette, 0.82), outline="")
        self.create_line([coord for point in points for coord in point],
                         fill=self.accent, width=2, smooth=True,
                         splinesteps=16)
        self.create_oval(points[-1][0] - 2.4, points[-1][1] - 2.4,
                         points[-1][0] + 2.4, points[-1][1] + 2.4,
                         fill=self.accent, outline=self.palette["card"],
                         width=1)


class KpiCard(SurfaceCard):
    """Metric card with icon chip, value, caption and optional sparkline."""

    def __init__(self, parent, palette, title, value, caption="", icon="",
                 accent=None, series=None):
        accent = accent or palette["accent"]
        super().__init__(parent, palette, height=132, padding=14)
        self.accent = accent
        top = tk.Frame(self.body, bg=palette["card"])
        top.pack(fill="x")
        chip = tk.Frame(top, width=30, height=30, bg=soft_tint(accent, palette, 0.78))
        chip.pack(side="right")
        chip.pack_propagate(False)
        if icon:
            tk.Label(chip, text=icon, bg=chip["bg"], fg=accent,
                     font=("Segoe UI Emoji", 13)).place(relx=.5, rely=.5,
                                                        anchor="center")
        tk.Label(top, text=title, bg=palette["card"], fg=palette["muted"],
                 anchor="e", font=fa(9, "semibold")).pack(
            side="right", padx=(0, 9))
        # اعداد KPI: مقادیر پولی با Vazirmatn SemiBold و بقیه با JetBrains Mono.
        self.value_label = tk.Label(self.body, text=str(value),
                                    bg=palette["card"], fg=palette["text"],
                                    anchor="e",
                                    font=_kpi_value_font(value))
        self.value_label.pack(fill="x", pady=(8, 0))
        if caption:
            tk.Label(self.body, text=caption, bg=palette["card"],
                     fg=accent, anchor="e",
                     font=fa(8, "regular")).pack(fill="x")
        self.spark = Sparkline(self.body, palette, accent, height=30)
        self.spark.pack(fill="x", pady=(4, 0))
        if series:
            self.spark.set_values(series)

    @staticmethod
    def _value_size(value):
        length = len(str(value))
        if length <= 12:
            return 17
        if length <= 18:
            return 14
        return 12

    def set_value(self, value, caption=None, series=None):
        self.value_label.configure(
            text=str(value),
            font=_kpi_value_font(value),
        )
        if caption is not None:
            for child in self.body.winfo_children():
                if isinstance(child, tk.Label) and child is not self.value_label:
                    child.configure(text=caption)
                    break
        if series is not None:
            self.spark.set_values(series)


class EmptyState(tk.Frame):
    def __init__(self, parent, palette, title, subtitle="", icon="◇"):
        super().__init__(parent, bg=palette["card"])
        self.palette = palette
        holder = tk.Frame(self, bg=palette["card"])
        holder.pack(expand=True, pady=22)
        tk.Label(holder, text=icon, bg=palette["card"], fg=palette["muted"],
                 font=("Segoe UI Emoji", 22)).pack()
        tk.Label(holder, text=title, bg=palette["card"], fg=palette["text"],
                 font=fa(11, "semibold")).pack(pady=(8, 0))
        if subtitle:
            tk.Label(holder, text=subtitle, bg=palette["card"],
                     fg=palette["muted"], font=fa(8, "regular"),
                     justify="right").pack(pady=(4, 0))


class ChartCanvas(tk.Canvas):
    """Responsive, theme-aware canvas chart with hover tooltips.

    Kinds: ``area`` (one or more line series), ``bar`` (grouped vertical
    bars), ``hbar`` (one horizontal series) and ``donut``.
    """

    def __init__(self, parent, palette, kind="area", height=220, unit="",
                 value_formatter=None):
        bg = palette["card"]
        super().__init__(parent, height=height, bg=bg,
                         highlightthickness=0, bd=0)
        install_safe_after()
        self.palette = palette
        self.kind = kind
        self.unit = unit
        self.value_formatter = value_formatter or compact_number
        self.labels = []
        self.series = []
        self.donut_items = []
        self.center_label = ""
        self.hover_index = None
        self.hover_slice = None
        self.progress = 1.0
        self._anim_job = None
        self._safe = SafeAfter.for_widget(self)
        self._points = []
        self._bars = []
        self._slices = []
        self.bind("<Configure>", lambda e: self._render(1.0))
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)

    # ---------------------------------------------------------------- API
    def set_series(self, labels, series, unit=None, animate=True):
        self.labels = list(labels or [])
        self.series = [dict(item) for item in (series or [])]
        if unit is not None:
            self.unit = unit
        self.donut_items = []
        self.hover_index = None
        if animate:
            self._start_animation()
        else:
            self._render(1.0)

    def set_donut(self, items, center_label="", unit=None, animate=True):
        self.donut_items = list(items or [])
        self.center_label = center_label
        if unit is not None:
            self.unit = unit
        self.labels = []
        self.series = []
        self.hover_slice = None
        if animate:
            self._start_animation()
        else:
            self._render(1.0)

    # ------------------------------------------------------------ animation
    def _start_animation(self):
        self._cancel_animation()
        self.progress = 0.0
        try:
            self._anim_job = self._safe.schedule(10, self._step_animation)
        except Exception:
            self._anim_job = None
            self._render(1.0)

    def _cancel_animation(self):
        if self._anim_job is not None:
            try:
                self._safe.cancel(self._anim_job)
            except Exception:
                pass
        self._anim_job = None

    def _step_animation(self):
        self._anim_job = None
        self.progress = min(1.0, self.progress + 0.16)
        self._render(self.progress)
        if self.progress < 1.0:
            self._anim_job = self._safe.schedule(18, self._step_animation)

    # ---------------------------------------------------------------- draw
    def _render(self, progress=1.0):
        self.delete("all")
        self._points, self._bars, self._slices = [], [], []
        try:
            self.update_idletasks()
        except tk.TclError:
            return
        width = max(self.winfo_width(), 240)
        height = max(self.winfo_height(), 150)
        if self.kind == "donut":
            self._draw_donut(width, height, progress)
        elif self.kind == "hbar":
            self._draw_hbar(width, height, progress)
        elif self.kind == "bar":
            self._draw_bars(width, height, progress)
        else:
            self._draw_area(width, height, progress)
        if self.hover_index is not None and self.kind != "donut":
            self._draw_hover(width, height)
        if self.hover_slice is not None and self.kind == "donut":
            self._draw_donut_tooltip(width, height)

    def _colors(self):
        palette = self.palette.get("chart") or [self.palette["accent"]]
        return palette

    def _empty(self, width, height, text="داده‌ای برای نمایش نیست"):
        self.create_text(width / 2, height / 2 - 4, text=text,
                         fill=self.palette["muted"],
                         font=fa(10, "regular"))
        self.create_text(width / 2, height / 2 + 16, text="◇",
                         fill=self.palette["border"],
                         font=fa(15, "regular"))

    def _grid(self, left, top, graph_w, graph_h, maximum):
        for index in range(4):
            y = top + graph_h * index / 3
            self.create_line(left, y, left + graph_w, y,
                             fill=self.palette["border"], dash=(2, 5))
            value = maximum * (1 - index / 3)
            self.create_text(left - 7, y, text=self.value_formatter(value * 0),
                             fill="", anchor="e")

    def _y_labels(self, left, top, graph_h, maximum):
        if maximum <= 0:
            return
        for index in range(4):
            y = top + graph_h * index / 3
            self.create_text(left - 8, y, text=compact_number(
                maximum * (1 - index / 3)), fill=self.palette["muted"],
                anchor="e", font=fa(7, "regular"))

    def _x_labels(self, left, graph_w, baseline, labels):
        if not labels:
            return
        count = len(labels)
        max_labels = max(2, int(graph_w / 62))
        step = max(1, math.ceil(count / max_labels))
        for index in range(0, count, step):
            x = left + graph_w * index / max(1, count - 1)
            self.create_text(x, baseline + 13, text=str(labels[index]),
                             fill=self.palette["muted"],
                             font=fa(7, "regular"))

    def _draw_area(self, width, height, progress):
        if not self.labels or not self.series:
            self._empty(width, height)
            return
        left, right, top, bottom = 46, 14, 18, 34
        graph_w, graph_h = max(1, width - left - right), max(1, height - top - bottom)
        baseline = top + graph_h
        maximum = max([0.0] + [
            float(v or 0) for item in self.series for v in item.get("values", [])
        ])
        if maximum <= 0:
            self._empty(width, height)
            return
        maximum *= 1.12
        self._y_labels(left, top, graph_h, maximum)

        for s_index, item in enumerate(self.series):
            values = [float(v or 0) for v in item.get("values", [])]
            if not values:
                continue
            color = item.get("color") or self._colors()[s_index % len(self._colors())]
            points = []
            for index, value in enumerate(values):
                x = left + graph_w * index / max(1, len(values) - 1)
                y = baseline - (value / maximum) * graph_h * progress
                points.append((x, y))
            if item.get("area", True):
                area = points + [(points[-1][0], baseline), (points[0][0], baseline)]
                self.create_polygon(
                    [coord for point in area for coord in point],
                    fill=soft_tint(color, self.palette, 0.84), outline="")
            if len(points) > 1:
                self.create_line(
                    [coord for point in points for coord in point],
                    fill=color, width=2.4, smooth=True, splinesteps=20)
            for point in points:
                self.create_oval(point[0] - 2.3, point[1] - 2.3,
                                 point[0] + 2.3, point[1] + 2.3,
                                 fill=color, outline=self.palette["card"])
            self._points.append((item.get("name", ""), points, color, values))

        self._x_labels(left, graph_w, baseline, self.labels)
        self._legend(width, self.series, self._colors())

    def _draw_bars(self, width, height, progress):
        if not self.labels or not self.series:
            self._empty(width, height)
            return
        left, right, top, bottom = 46, 14, 18, 38
        graph_w, graph_h = max(1, width - left - right), max(1, height - top - bottom)
        baseline = top + graph_h
        maximum = max([0.0] + [
            float(v or 0) for item in self.series for v in item.get("values", [])
        ])
        if maximum <= 0:
            self._empty(width, height)
            return
        maximum *= 1.12
        self._y_labels(left, top, graph_h, maximum)
        slot = graph_w / max(1, len(self.labels))
        group = min(38.0, slot * 0.66)
        bar_w = max(3.0, group / max(1, len(self.series)) - 2)
        for index, label in enumerate(self.labels):
            center = left + slot * (index + 0.5)
            for s_index, item in enumerate(self.series):
                values = item.get("values", [])
                if index >= len(values):
                    continue
                value = float(values[index] or 0)
                color = item.get("color") or self._colors()[s_index % len(self._colors())]
                offset = (s_index - (len(self.series) - 1) / 2) * (bar_w + 2)
                bar_h = value / maximum * graph_h * progress
                x0 = center + offset - bar_w / 2
                self._round_rect(x0, baseline - bar_h, x0 + bar_w, baseline,
                                 min(5, bar_w / 2), color)
                self._bars.append((index, (x0, baseline - bar_h,
                                           x0 + bar_w, baseline)))
        self._x_labels(left, graph_w, baseline, self.labels)
        self._legend(width, self.series, self._colors())

    def _draw_hbar(self, width, height, progress):
        if not self.labels or not self.series:
            self._empty(width, height)
            return
        values = [float(v or 0) for v in self.series[0].get("values", [])]
        if not any(values):
            self._empty(width, height)
            return
        maximum = max(values) or 1
        label_w = min(118, max(70, width * 0.24))
        left, right = 10, width - label_w - 16
        value_w = 56
        top, bottom = 10, 10
        row_h = max(24, (height - top - bottom) / max(1, len(values)))
        bar_h = min(12, row_h * 0.46)
        for index, value in enumerate(values):
            y = top + index * row_h + row_h / 2
            self.create_text(width - 10, y, text=self.labels[index],
                             fill=self.palette["text"], anchor="e",
                             font=fa(8, "semibold"))
            self.create_rectangle(left, y - bar_h / 2,
                                  right - value_w, y + bar_h / 2,
                                  fill=self.palette.get("surface_alt",
                                                        self.palette["bg"]),
                                  outline="")
            bar_w = max(0, (right - value_w - left) * value / maximum * progress)
            color = self._colors()[index % len(self._colors())]
            self._round_rect(left, y - bar_h / 2, left + bar_w,
                             y + bar_h / 2, bar_h / 2, color)
            self.create_text(right - value_w + 4, y,
                             text=compact_number(value), anchor="w",
                             fill=color, font=fa(8, "semibold"))
            self._bars.append((index, (left, y - row_h / 2,
                                       right, y + row_h / 2)))

    def _donut_geometry(self, width, height):
        legend_w = min(128, max(92, width * 0.34))
        radius = min(60, height / 2 - 16, (width - legend_w - 30) / 2)
        radius = max(26, radius)
        return radius, width - radius - 16, height / 2, legend_w

    def _draw_donut(self, width, height, progress):
        if not self.donut_items:
            self._empty(width, height)
            return
        total = sum(float(v or 0) for _, v in self.donut_items)
        if total <= 0:
            self._empty(width, height)
            return
        radius, cx, cy, legend_w = self._donut_geometry(width, height)
        start = 90.0
        for index, (label, value) in enumerate(self.donut_items):
            value = float(value or 0)
            extent = value / total * 360 * progress
            color = self._colors()[index % len(self._colors())]
            self.create_arc(cx - radius, cy - radius, cx + radius, cy + radius,
                            start=start, extent=-extent, fill=color,
                            outline=self.palette["card"], width=2)
            self._slices.append((index, start, start - extent, color))
            start -= extent
        inner = radius * 0.62
        self.create_oval(cx - inner, cy - inner, cx + inner, cy + inner,
                         fill=self.palette["card"], outline="")
        self.create_text(cx, cy - 7, text=compact_number(total),
                         fill=self.palette["text"],
                         font=mono(14, "bold"))
        if self.center_label:
            self.create_text(cx, cy + 12, text=self.center_label,
                             fill=self.palette["muted"],
                             font=fa(8, "regular"))

        legend_x = 10
        legend_y = max(10, cy - min(len(self.donut_items), 6) * 15 + 4)
        for index, (label, value) in enumerate(self.donut_items[:6]):
            color = self._colors()[index % len(self._colors())]
            self.create_oval(legend_x, legend_y + 3,
                             legend_x + 8, legend_y + 11,
                             fill=color, outline="")
            short = label if len(label) <= 15 else label[:14] + "…"
            self.create_text(legend_x + 13, legend_y + 7,
                             text=f"{short}  {value / total * 100:.0f}%",
                             fill=self.palette["text"], anchor="w",
                             font=fa(8, "regular"))
            legend_y += 18

    def _round_rect(self, x0, y0, x1, y1, radius, color):
        radius = max(0, min(radius, (x1 - x0) / 2, (y1 - y0) / 2))
        points = [
            x0 + radius, y0, x1 - radius, y0, x1, y0,
            x1, y0 + radius, x1, y1 - radius, x1, y1,
            x1 - radius, y1, x0 + radius, y1, x0, y1,
            x0, y1 - radius, x0, y0 + radius, x0, y0,
        ]
        self.create_polygon(points, smooth=True, splinesteps=12,
                            fill=color, outline="")

    def _legend(self, width, series, colors):
        if len(series) <= 1:
            return
        x = 12
        y = 8
        for index, item in enumerate(series):
            color = item.get("color") or colors[index % len(colors)]
            self.create_oval(x, y + 2, x + 8, y + 10, fill=color, outline="")
            self.create_text(x + 13, y + 6, text=item.get("name", ""),
                             fill=self.palette["muted"], anchor="w",
                             font=fa(7, "regular"))
            x += 24 + max(44, len(item.get("name", "")) * 6)

    # --------------------------------------------------------------- hover
    def _nearest_index(self, x, width):
        if not self.labels:
            return None
        left, right = 46, 14
        graph_w = max(1, width - left - right)
        if self.kind == "bar":
            slot = graph_w / max(1, len(self.labels))
            index = int((x - left) // slot)
        else:
            index = round((x - left) / graph_w * (len(self.labels) - 1))
        return max(0, min(len(self.labels) - 1, index))

    def _on_motion(self, event):
        if self.kind == "donut":
            index = self._slice_at(event.x, event.y)
            if index != self.hover_slice:
                self.hover_slice = index
                self._render(1.0)
            return
        if self.kind == "hbar":
            index = None
            for row_index, box in self._bars:
                if box[1] <= event.y <= box[3]:
                    index = row_index
                    break
        else:
            index = self._nearest_index(event.x, max(self.winfo_width(), 240))
        if index != self.hover_index:
            self.hover_index = index
            self._render(1.0)

    def _on_leave(self, _event=None):
        if self.hover_index is not None or self.hover_slice is not None:
            self.hover_index = None
            self.hover_slice = None
            self._render(1.0)

    def _slice_at(self, x, y):
        if not self._slices:
            return None
        width = max(self.winfo_width(), 240)
        height = max(self.winfo_height(), 150)
        radius, cx, cy, _legend_w = self._donut_geometry(width, height)
        dx, dy = x - cx, cy - y
        if math.hypot(dx, dy) > radius or math.hypot(dx, dy) < radius * .62:
            return None
        angle = (math.degrees(math.atan2(dy, dx)) + 360) % 360
        for index, start, end, _color in self._slices:
            start %= 360
            end %= 360
            if start >= end:
                inside = angle <= start and angle >= end
            else:
                inside = angle <= start or angle >= end
            if inside:
                return index
        return None

    def _tooltip(self, x, y, title, rows):
        if not rows:
            return
        family = family_of(self.palette)
        width = max(112, max(len(title), *(len(name) + len(value) + 2
                                          for name, value in rows)) * 7 + 22)
        height = 22 + len(rows) * 16 + 8
        left = min(max(6, x - width / 2), self.winfo_width() - width - 6)
        top = max(6, y - height - 12)
        self.create_rectangle(left, top, left + width, top + height,
                              fill=self.palette["text"], outline="",
                              stipple="")
        self.create_text(left + width - 8, top + 10, text=title,
                         anchor="e", fill=self.palette.get(
                             "accent_contrast", "#FFFFFF"),
                         font=fa(8, "semibold"))
        row_y = top + 26
        for name, value in rows:
            self.create_text(left + width - 8, row_y, text=name,
                             anchor="e", fill=self.palette.get(
                                 "accent_contrast", "#FFFFFF"),
                             font=fa(7, "regular"))
            self.create_text(left + 8, row_y, text=value, anchor="w",
                             fill=self.palette.get("accent_contrast", "#FFFFFF"),
                             font=fa(7, "semibold"))
            row_y += 16

    def _draw_hover(self, width, height):
        index = self.hover_index
        if index is None:
            return
        if self.kind in ("area", "bar"):
            left, right = 46, 14
            top, bottom = 18, 34
            graph_w = max(1, width - left - right)
            x = left + graph_w * index / max(1, len(self.labels) - 1)
            self.create_line(x, top, x, height - bottom,
                             fill=self.palette["muted"], dash=(2, 3))
            rows = []
            for name, points, _color, values in self._points:
                if index < len(values):
                    rows.append((name, self.value_formatter(values[index])))
            if not rows:
                for item in self.series:
                    if index < len(item.get("values", [])):
                        rows.append((item.get("name", ""),
                                     self.value_formatter(item["values"][index])))
            label = self.labels[index] if index < len(self.labels) else ""
            self._tooltip(x, top + 8, str(label), rows)
        elif self.kind == "hbar":
            row = next((box for i, box in self._bars if i == index), None)
            if row is None:
                return
            y = (row[1] + row[3]) / 2
            value = self.series[0]["values"][index]
            self._tooltip(width - 20, y, str(self.labels[index]),
                          [(self.series[0].get("name", "مقدار"),
                            self.value_formatter(value))])

    def _draw_donut_tooltip(self, width, height):
        if self.hover_slice is None or not self.donut_items:
            return
        label, value = self.donut_items[self.hover_slice]
        total = sum(float(v or 0) for _, v in self.donut_items) or 1
        self._tooltip(width / 2, height / 2, str(label),
                      [(f"{value / total * 100:.1f}%",
                        self.value_formatter(value))])


_DIALOG_SKIP = (
    tk.Button, tk.Checkbutton, tk.Radiobutton,
    ttk.Button, ttk.Checkbutton, ttk.Radiobutton,
)


def _widget_color(widget, option):
    try:
        return str(widget.cget(option)).lower()
    except (tk.TclError, AttributeError):
        return ""


def _font_shape(widget):
    try:
        from tkinter import font as tkfont
        f = tkfont.Font(root=widget, font=widget.cget("font"))
        return abs(int(f.actual("size"))), str(f.actual("weight"))
    except (tk.TclError, ValueError, AttributeError):
        return 0, "normal"


def harmonize_dialog(window, palette=None, header=True):
    """هم‌رنگ و هم‌قلم کردن دیالوگ‌های قدیمی بدون دست‌زدن به دکمه‌ها.

    فقط ظاهر پنجره، عناوین، سطوح ورودی و رنگ متن‌ها را با پالت فعال
    هماهنگ می‌کند. هیچ command، binding، تصویر یا تنظیم دکمه‌ای تغییر
    نمی‌کند.
    """
    if palette is None:
        from electrocalc.config.themes import active_palette
        palette = active_palette()
    from electrocalc.config import constants as C

    p = palette
    try:
        window.configure(bg=p["bg"])
    except tk.TclError:
        return window

    children = window.winfo_children()
    if header:
        strip = tk.Frame(window, bg=p["accent"], height=4)
        strip.pack_propagate(False)
        try:
            if children:
                strip.pack(fill="x", side="top", before=children[0])
            else:
                strip.pack(fill="x", side="top")
        except tk.TclError:
            strip.pack(fill="x", side="top")

    header_bg = str(C.COLOR_HEADER_BG).lower()
    gray_tokens = {
        str(C.COLOR_BG).lower(), "#f5f5f5", "#f0f0f0", "#eeeeee",
    }
    dark_tokens = {"systemwindowtext", "systembuttontext",
                   "#000000", "black", ""}

    def style_title(label):
        try:
            info = label.pack_info()
            if info.get("side", "top") not in ("top", None):
                return
            label.pack_configure(fill="x", padx=0, pady=0, ipady=13,
                                 side="top")
        except (tk.TclError, KeyError):
            return
        label.configure(bg=p["card"], fg=p["text"], anchor="e", padx=20,
                        font=fa(15, "bold"))

    def walk(widget):
        for child in widget.winfo_children():
            if isinstance(child, _DIALOG_SKIP):
                continue
            try:
                if isinstance(child, tk.Label) and not child.cget("image"):
                    size, weight = _font_shape(child)
                    bg = _widget_color(child, "bg")
                    fg = _widget_color(child, "fg")
                    if (child.master is window and header and size >= 14
                            and bg != header_bg):
                        style_title(child)
                    else:
                        if fg in (header_bg,) and bg != header_bg:
                            child.configure(fg=p["text"])
                        elif fg in dark_tokens and bg != header_bg:
                            child.configure(fg=p["text"])
                        if bg in gray_tokens and child.master is not window:
                            child.configure(bg=p["bg"])
                elif isinstance(child, (tk.Frame, tk.Canvas, tk.Listbox)):
                    bg = _widget_color(child, "bg")
                    if bg in gray_tokens:
                        child.configure(bg=p["bg"])
                    if isinstance(child, tk.Listbox):
                        child.configure(bg=p["card"], fg=p["text"],
                                        selectbackground=p["accent"],
                                        selectforeground=p["accent_contrast"])
                    border = _widget_color(child, "highlightbackground")
                    if border:
                        child.configure(highlightbackground=p["border"])
                elif isinstance(child, tk.Text):
                    child.configure(bg=p["card"], fg=p["text"],
                                    insertbackground=p["text"],
                                    selectbackground=p["accent"],
                                    selectforeground=p["accent_contrast"])
                elif isinstance(child, tk.Entry):
                    bg = _widget_color(child, "bg")
                    if bg in gray_tokens or bg in ("white", "#ffffff"):
                        child.configure(bg=p["card"])
                    child.configure(fg=p["text"],
                                    insertbackground=p["text"],
                                    selectbackground=p["accent"],
                                    selectforeground=p["accent_contrast"])
            except tk.TclError:
                continue
            walk(child)

    walk(window)
    try:
        window.update_idletasks()
        geo = window.geometry()
        size, _, offset = geo.partition("+")
        cur_w, _, cur_h = size.partition("x")
        cur_w, cur_h = int(cur_w), int(cur_h)
        req_w, req_h = window.winfo_reqwidth(), window.winfo_reqheight()
        avail_w, avail_h = work_area(window)
        frame_w, frame_h = window_frame(window)
        new_w = min(max(cur_w, req_w), max(320, avail_w - 40 - frame_w))
        new_h = min(max(cur_h, req_h), max(240, avail_h - 40 - frame_h))
        if new_w > cur_w or new_h > cur_h:
            parts = offset.split("+")
            if len(parts) == 2:
                x, y = int(parts[0]), int(parts[1])
            else:
                x, y = window.winfo_rootx(), window.winfo_rooty()
            x += (cur_w - new_w) // 2
            y += (cur_h - new_h) // 2
            x = max(0, min(x, avail_w - new_w - frame_w))
            y = max(0, min(y, avail_h - new_h - frame_h))
            window.geometry(f"{new_w}x{new_h}+{x}+{y}")
    except (tk.TclError, ValueError):
        pass
    return window
