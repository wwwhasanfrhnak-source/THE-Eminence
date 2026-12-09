"""Shared THE Eminence desktop design tokens and ttk styling helpers."""

import os
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from PIL import Image, ImageSequence

from electrocalc.utils.paths import assets_dir
from electrocalc.ui.font_system import (
    FONT_FA, FONT_MONO, fa, mono,
)
from electrocalc.ui.zoom import photo_image

TOKENS = {
    "font_family": FONT_FA,
    "font_brand": "Inter",
    "font_mono": FONT_MONO,
    "font_small": 9,
    "font_body": 10,
    "font_section": 12,
    "font_title": 20,
    "space_xs": 4,
    "space_sm": 8,
    "space_md": 16,
    "space_lg": 24,
    "space_xl": 32,
    "radius_sm": 6,
    "radius_md": 10,
    "radius_lg": 12,
}

PREMIUM_PALETTES = {
    "light": {
        "bg": "#F4F6FB", "sidebar": "#FFFFFF", "card": "#FFFFFF",
        "surface_alt": "#F2F4FC", "border": "#C3C6D7",
        "accent": "#2563EB", "accent_soft": "#E8EEFE",
        "accent_contrast": "#FFFFFF", "text": "#131B2E",
        "muted": "#434655", "h_start": "#1D4ED8", "h_end": "#2563EB",
        "secondary": "#00687A", "active_bg": "#E3EBFD",
        "success": "#047857", "success_soft": "#D1FAE5",
        "danger": "#BA1A1A", "danger_soft": "#FFDAD6",
        "warning": "#9A3412", "warning_soft": "#FEF3C7",
        "info": "#00687A", "info_soft": "#E0F7FA",
        "status_bar": "#FFFFFF",
        "chart": ["#2563EB", "#06B6D4", "#047857", "#F59E0B",
                  "#BA1A1A", "#7C3AED", "#DB2777", "#0891B2"],
    },
    "dark": {
        "bg": "#0B1326", "sidebar": "#060E20", "card": "#131B2E",
        "surface_alt": "#171F33", "border": "#2C354D",
        "accent": "#2563EB", "accent_soft": "#1E2C55",
        "accent_contrast": "#FFFFFF", "text": "#DAE2FD",
        "muted": "#8D90A0", "h_start": "#618BFF", "h_end": "#2563EB",
        "secondary": "#155E75", "active_bg": "#22345C",
        "success": "#34D399", "success_soft": "#064E3B",
        "danger": "#DC2626", "danger_soft": "#3D0C10",
        "warning": "#FBBF24", "warning_soft": "#3D2A10",
        "info": "#4CD7F6", "info_soft": "#0C3542",
        "status_bar": "#060E20",
        "chart": ["#618BFF", "#4CD7F6", "#34D399", "#FBBF24",
                  "#FF8A80", "#A78BFA", "#F472B6", "#2DD4BF"],
    },
    "windows11_light": {
        "bg": "#F4F6FB", "sidebar": "#FFFFFF", "card": "#FFFFFF",
        "border": "#C3C6D7", "accent": "#2563EB", "text": "#131B2E",
        "muted": "#434655", "h_start": "#1D4ED8", "h_end": "#2563EB",
        "surface_alt": "#F2F4FC", "accent_soft": "#E8EEFE",
        "accent_contrast": "#FFFFFF", "success": "#047857",
        "danger": "#BA1A1A", "warning": "#9A3412", "info": "#00687A",
    },
    "windows11_dark": {
        "bg": "#0B1326", "sidebar": "#060E20", "card": "#131B2E",
        "border": "#2C354D", "accent": "#2563EB", "text": "#DAE2FD",
        "muted": "#8D90A0", "h_start": "#618BFF", "h_end": "#2563EB",
        "surface_alt": "#171F33", "accent_soft": "#1E2C55",
        "accent_contrast": "#FFFFFF", "success": "#34D399",
        "danger": "#DC2626", "warning": "#FBBF24", "info": "#4CD7F6",
    },
}


def _mix_hex(color_a, color_b, ratio):
    """Blend two #rrggbb colors without importing the UI toolkit layer."""
    def rgb(value):
        value = str(value or "").lstrip("#")
        if len(value) == 3:
            value = "".join(ch * 2 for ch in value)
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))

    a, b = rgb(color_a), rgb(color_b)
    return "#{:02x}{:02x}{:02x}".format(
        *(round(x + (y - x) * ratio) for x, y in zip(a, b))
    )


def complete_palette(palette):
    """Fill optional semantic tokens for legacy and custom themes."""
    palette = dict(palette)
    dark = str(palette.get("bg", "#FFFFFF")).lstrip("#")[:2].lower() < "80"
    card = palette.get("card", "#FFFFFF")
    bg = palette.get("bg", "#F4F1EA")
    accent = palette.get("accent", "#1F5C55")
    palette.setdefault("surface_alt", _mix_hex(bg, card, 0.45))
    palette.setdefault("accent_soft", _mix_hex(accent, card, 0.86 if not dark else 0.78))
    palette.setdefault("accent_contrast", "#0B1512" if dark else "#FFFFFF")
    palette.setdefault("success_soft", _mix_hex(palette.get("success", "#2E8068"), card, 0.86))
    palette.setdefault("danger_soft", _mix_hex(palette.get("danger", "#B8574B"), card, 0.88))
    palette.setdefault("warning", "#D8AE6A" if dark else "#B07C35")
    palette.setdefault("warning_soft", _mix_hex(palette["warning"], card, 0.86))
    palette.setdefault("info", "#7EB3D4" if dark else "#3E6D8C")
    palette.setdefault("info_soft", _mix_hex(palette["info"], card, 0.86))
    palette.setdefault("secondary", palette.get("h_end", accent))
    palette.setdefault("active_bg", palette.get("accent_soft", card))
    palette.setdefault("status_bar", palette.get("bg", card))
    chart = PREMIUM_PALETTES["dark" if dark else "light"]["chart"]
    palette.setdefault("chart", list(chart))
    return palette

def premium_palette(name_or_dict="light"):
    """Accept a palette name (str) or a partial palette dict and fill gaps."""
    if isinstance(name_or_dict, dict):
        palette = dict(PREMIUM_PALETTES["light"])
        palette.update(name_or_dict)
        return complete_palette(palette)
    return complete_palette(dict(PREMIUM_PALETTES.get(
        name_or_dict, PREMIUM_PALETTES["light"])))

def current_scale() -> float:
    """Current CustomTkinter widget scale (1.0 when unavailable)."""
    try:
        import customtkinter as ctk
        return max(0.1, float(ctk.ScalingTracker.widget_scaling))
    except Exception:
        return 1.0


def scaled_px(value, scale=None) -> int:
    """Scale a pixel metric with the active UI zoom."""
    factor = current_scale() if scale is None else float(scale)
    try:
        return max(1, int(round(float(value) * factor)))
    except (TypeError, ValueError):
        return max(1, int(value))


def apply_zoom_metrics(style: ttk.Style, scale=None):
    """Re-apply pixel metrics that ttk does not scale on its own."""
    factor = current_scale() if scale is None else float(scale)

    def px(value):
        return scaled_px(value, factor)

    try:
        style.configure("Treeview", rowheight=px(38))
        style.configure("Treeview.Heading", padding=(px(12), px(10)))
        style.configure("TButton", padding=(px(14), px(9)))
        style.configure("Accent.TButton", padding=(px(14), px(9)))
        style.configure("Ghost.TButton", padding=(px(14), px(9)))
        style.configure("Small.TButton", padding=(px(9), px(5)))
        style.configure("TEntry", padding=(px(12), px(8)))
        style.configure("TCombobox", padding=(px(10), px(7)),
                        arrowsize=px(15))
        style.configure("TSpinbox", padding=(px(8), px(6)))
        style.configure("TLabelframe", padding=px(14))
        style.configure("TNotebook.Tab", padding=(px(18), px(9)))
        style.configure("TProgressbar", thickness=px(8))
        style.configure("Vertical.TScrollbar", width=px(10),
                        arrowsize=px(9))
    except Exception:
        pass


def work_area(widget):
    """Usable desktop size (excludes the taskbar on Windows)."""
    try:
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(
                0x0030, 0, ctypes.byref(rect), 0):
            width = rect.right - rect.left
            height = rect.bottom - rect.top
            if width > 0 and height > 0:
                return width, height
    except Exception:
        pass
    return widget.winfo_screenwidth(), widget.winfo_screenheight()


def window_frame(win) -> tuple:
    """Total border/title-bar extent (width, height) added around a window."""
    try:
        import ctypes
        from ctypes import wintypes
        hwnd = win.winfo_id()
        root_hwnd = ctypes.windll.user32.GetAncestor(hwnd, 2) or hwnd
        style = ctypes.windll.user32.GetWindowLongW(root_hwnd, -16)
        ex_style = ctypes.windll.user32.GetWindowLongW(root_hwnd, -20)
        rect = wintypes.RECT(0, 0, 0, 0)
        if ctypes.windll.user32.AdjustWindowRectEx(
                ctypes.byref(rect), style, False, ex_style):
            width = max(0, rect.right - rect.left)
            height = max(0, rect.bottom - rect.top)
            if width or height:
                return width, height
        try:
            dpi = ctypes.windll.user32.GetDpiForWindow(root_hwnd) or 96
        except Exception:
            dpi = 96
        factor = max(1.0, dpi / 96.0)
        return max(1, int(16 * factor)), max(1, int(39 * factor))
    except Exception:
        return 16, 40


def fit_dialog(win, width, height, parent=None, margin=4):
    """Size and center a dialog inside the usable desktop area."""
    avail_w, avail_h = work_area(win)
    frame_w, frame_h = window_frame(win)
    w = max(320, min(int(width), avail_w - margin * 2 - frame_w))
    h = max(240, min(int(height), avail_h - margin * 2 - frame_h))
    if parent is not None:
        try:
            px = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        except tk.TclError:
            px = py = 0
    else:
        px = (avail_w - w) // 2
        py = (avail_h - h) // 2
    px = max(0, min(px, avail_w - w - frame_w))
    py = max(0, min(py, avail_h - h - frame_h))
    win.geometry(f"{w}x{h}+{px}+{py}")
    return w, h


def apply_ttk_styles(style: ttk.Style, palette: dict, font_family: str = FONT_FA):
    """Apply the shared engineering workspace styling to every ttk control."""
    palette = complete_palette(palette)
    try:
        style.theme_use("clam")
    except Exception:
        pass

    p = palette
    bg, card = p["bg"], p["card"]
    surface, border = p.get("surface_alt", bg), p["border"]
    text, muted, accent = p["text"], p["muted"], p["accent"]
    accent_soft = p.get("accent_soft", card)
    accent_text = p.get("accent_contrast", "#FFFFFF")
    # تایپوگرافی از مرکز واحد font_system می‌آید؛ وزن‌ها در همهٔ تب‌ها یکسان‌اند.
    body_font = fa(TOKENS["font_body"], "regular")
    small_font = fa(TOKENS["font_small"], "regular")
    tiny_font = fa(8, "regular")
    label_font = fa(9, "semibold")
    # جداول داده: متن سلول‌ها Vazirmatn Medium و عنوان ستون‌ها SemiBold.
    table_font = fa(10, "medium")
    table_head_font = fa(10, "semibold")
    section_font = fa(TOKENS["font_section"], "semibold")
    title_font = fa(TOKENS["font_title"], "bold")
    button_font = fa(TOKENS["font_body"], "semibold")
    small_button_font = fa(8, "semibold")
    mono_font = mono(TOKENS["font_body"], "regular")

    def configure(name, **options):
        try:
            style.configure(name, **options)
        except Exception:
            pass

    def mapping(name, **options):
        try:
            style.map(name, **options)
        except Exception:
            pass

    # ---------- frames and labels ----------
    configure("TFrame", background=bg)
    configure("Card.TFrame", background=card)
    configure("Surface.TFrame", background=surface)
    configure("Page.TFrame", background=bg)
    configure("TLabel", background=bg, foreground=text, font=body_font)
    configure("Card.TLabel", background=card, foreground=text, font=body_font)
    configure("Muted.TLabel", background=bg, foreground=muted, font=small_font)
    configure("CardMuted.TLabel", background=card, foreground=muted,
              font=small_font)
    configure("Section.TLabel", background=bg, foreground=text,
              font=section_font)
    configure("CardSection.TLabel", background=card, foreground=text,
              font=section_font)
    configure("Title.TLabel", background=bg, foreground=text, font=title_font)
    configure("Accent.TLabel", background=bg, foreground=accent,
              font=button_font)
    configure("Mono.TLabel", background=bg, foreground=text, font=mono_font)
    configure("CardMono.TLabel", background=card, foreground=text,
              font=mono_font)
    configure("Status.TLabel", background=p.get("status_bar", card),
              foreground=muted, font=tiny_font)

    configure("TLabelframe", background=bg, bordercolor=border,
              relief="solid", borderwidth=1, padding=14)
    configure("TLabelframe.Label", background=bg, foreground=text,
              font=section_font)
    configure("TSeparator", background=border)

    # ---------- buttons ----------
    configure("TButton", font=button_font,
              padding=(14, 9), borderwidth=1, relief="flat",
              background=card, foreground=text,
              bordercolor=border, lightcolor=border, darkcolor=border,
              focuscolor=bg)
    mapping("TButton",
            background=[("disabled", surface), ("pressed", surface),
                        ("active", surface)],
            foreground=[("disabled", muted), ("active", text)],
            bordercolor=[("active", accent)],
            lightcolor=[("active", accent)],
            darkcolor=[("active", accent)])

    configure("Accent.TButton", background=accent, foreground=accent_text,
              bordercolor=accent, lightcolor=accent, darkcolor=accent,
              font=button_font)
    mapping("Accent.TButton",
            background=[("disabled", border), ("pressed", p.get("secondary", accent)),
                        ("active", p.get("secondary", accent))],
            foreground=[("disabled", muted), ("active", accent_text)],
            bordercolor=[("active", p.get("secondary", accent))],
            lightcolor=[("active", p.get("secondary", accent))],
            darkcolor=[("active", p.get("secondary", accent))])

    configure("Ghost.TButton", background=bg, foreground=accent,
              bordercolor=bg, lightcolor=bg, darkcolor=bg,
              font=button_font)
    mapping("Ghost.TButton",
            background=[("active", accent_soft), ("pressed", accent_soft)],
            foreground=[("active", accent), ("pressed", accent)],
            bordercolor=[("active", accent_soft), ("pressed", accent_soft)],
            lightcolor=[("active", accent_soft), ("pressed", accent_soft)],
            darkcolor=[("active", accent_soft), ("pressed", accent_soft)])

    configure("Danger.TButton", background=p["danger"],
              foreground="#FFFFFF", bordercolor=p["danger"],
              lightcolor=p["danger"], darkcolor=p["danger"])
    mapping("Danger.TButton",
            background=[("active", p.get("secondary", p["danger"])),
                        ("pressed", p.get("secondary", p["danger"]))])

    configure("Small.TButton", font=small_button_font, padding=(9, 5))

    # ---------- treeview (جداول داده — شامل مقادیر «تومان») ----------
    configure("Treeview", background=card, foreground=text,
              fieldbackground=card, bordercolor=border,
              font=table_font, rowheight=28)
    configure("Treeview.Heading", background=surface, foreground=text,
              font=table_head_font, bordercolor=border, relief="flat")
    mapping("Treeview.Heading",
            background=[("active", p.get("secondary", surface))])

    # ---------- inputs ----------
    configure("TEntry", fieldbackground=card, foreground=text,
              insertcolor=text, bordercolor=border,
              lightcolor=border, darkcolor=border,
              padding=(12, 8), relief="flat", borderwidth=1)
    mapping("TEntry",
            bordercolor=[("focus", accent)],
            lightcolor=[("focus", accent)],
            darkcolor=[("focus", accent)],
            foreground=[("disabled", muted)],
            fieldbackground=[("disabled", surface)])

    configure("TCombobox", fieldbackground=card, background=card,
              foreground=text, arrowcolor=accent, bordercolor=border,
              lightcolor=border, darkcolor=border,
              arrowsize=15, padding=(10, 7), relief="flat", borderwidth=1)
    mapping("TCombobox",
            fieldbackground=[("readonly", card), ("disabled", surface)],
            foreground=[("readonly", text), ("disabled", muted)],
            bordercolor=[("focus", accent)],
            lightcolor=[("focus", accent)],
            darkcolor=[("focus", accent)],
            arrowcolor=[("active", accent)])
    try:
        style.configure("TCombobox.Listbox",
                        background=card, foreground=text,
                        selectbackground=accent_soft,
                        selectforeground=text,
                        borderwidth=0, font=body_font)
    except Exception:
        pass

    configure("TSpinbox", fieldbackground=card, foreground=text,
              insertcolor=text, bordercolor=border, arrowcolor=accent,
              padding=(8, 6))
    configure("TScale", background=bg, troughcolor=surface,
              sliderrelief="flat")

    for cls in ("TRadiobutton", "TCheckbutton"):
        configure(cls, background=bg, foreground=text,
                  font=body_font,
                  indicatorbackground=card, indicatorforeground=accent,
                  selectcolor=card, focuscolor=bg)
        mapping(cls,
                background=[("active", bg)],
                foreground=[("disabled", muted)],
                indicatorbackground=[("selected", accent)],
                indicatorforeground=[("selected", accent_text)])

    # ---------- tables ----------
    configure("Treeview", background=card, foreground=text,
              fieldbackground=card, bordercolor=border,
              lightcolor=border, darkcolor=border,
              rowheight=38, borderwidth=1, relief="flat",
              font=table_font)
    configure("Treeview.Heading", background=surface, foreground=muted,
              bordercolor=border, lightcolor=surface, darkcolor=surface,
              font=table_head_font, padding=(12, 10), relief="flat")
    mapping("Treeview.Heading",
            background=[("active", accent_soft)],
            foreground=[("active", accent)])
    mapping("Treeview",
            background=[("selected", accent)],
            foreground=[("selected", accent_text)])

    # ---------- scrollbars ----------
    for name in ("Vertical.TScrollbar", "Horizontal.TScrollbar",
                 "Touch.Vertical.TScrollbar"):
        configure(name, background=border, troughcolor=bg,
                  bordercolor=bg, lightcolor=border, darkcolor=border,
                  arrowcolor=muted, gripcount=0, relief="flat",
                  borderwidth=0)
        mapping(name,
                background=[("active", muted), ("pressed", accent)],
                arrowcolor=[("active", accent)],
                lightcolor=[("active", muted), ("pressed", accent)],
                darkcolor=[("active", muted), ("pressed", accent)])
    configure("Vertical.TScrollbar", width=10, arrowsize=9)

    # ---------- notebook, progress, panes ----------
    configure("TNotebook", background=bg, borderwidth=0,
              tabmargins=(0, 0, 0, 0))
    configure("TNotebook.Tab", background=surface, foreground=muted,
              padding=(18, 9), borderwidth=0,
              font=button_font)
    mapping("TNotebook.Tab",
            background=[("selected", card), ("active", accent_soft)],
            foreground=[("selected", accent), ("active", text)])
    configure("TProgressbar", background=accent, troughcolor=surface,
              bordercolor=surface, lightcolor=accent, darkcolor=accent,
              thickness=8)
    configure("TPanedwindow", background=bg)
    configure("Sash", background=border, sashthickness=6)
    apply_zoom_metrics(style)


def configure_ttk(style: ttk.Style, palette_name="light"):
    palette = premium_palette(palette_name)
    apply_ttk_styles(style, palette, font_family=TOKENS["font_family"])

# ==== توابع سازگاری (حالا هم رشته و هم دیکشنری قبول می‌کنن) ====
def style_toplevel(window, palette="light"):
    p = premium_palette(palette)
    try:
        window.configure(bg=p["bg"])
    except Exception:
        pass

def style_label(label, palette="light"):
    p = premium_palette(palette)
    try:
        label.configure(bg=p["bg"], fg=p["text"])
    except Exception:
        pass

def style_frame(frame, palette="light"):
    p = premium_palette(palette)
    try:
        frame.configure(bg=p["bg"])
    except Exception:
        pass

def style_button(button, palette="light"):
    p = premium_palette(palette)
    try:
        button.configure(bg=p["accent"], fg="#FFFFFF")
    except Exception:
        pass


# ==== دکمه‌های گرد استاندارد (pill) ====
PILL_COLORS = {
    "confirm": "#10B981",
    "save": "#10B981",
    "cancel": "#EF4444",
    "add": "#2563EB",
    "new": "#2563EB",
    "primary": "#2563EB",
}
PILL_HOVER = {
    "confirm": "#0EA371",
    "save": "#0EA371",
    "cancel": "#DC2626",
    "add": "#1D4ED8",
    "new": "#1D4ED8",
    "primary": "#1D4ED8",
}


def _pill_kind(kind, text=""):
    """نقش دکمه از kind یا خودکار از روی متن فارسی تشخیص داده می‌شود."""
    k = str(kind or "").strip().lower()
    t = str(text or "")
    if k in ("cancel", "close", "reject", "انصراف") or "انصراف" in t:
        return "cancel"
    if k in ("add", "new", "create", "افزودن", "جدید", "ایجاد") or any(
            w in t for w in ("افزودن", "جدید", "ایجاد")):
        return "add"
    return "confirm"


# آیکون پیش‌فرض هر نقش — Confirm.gif / Cancel.gif / add.gif
_PILL_ICON_BY_ROLE = {
    "confirm": "confirm",
    "cancel": "cancel",
    "add": "add",
}

# تشخیص ریز آیکون از روی متن دکمه — اولین تطبیق برنده است
_PILL_ICON_RULES = (
    (("حذف", "delete", "remove"), "delete"),
    (("ویرایش", "edit", "modify"), "edit"),
    (("بروزرسانی", "بارگذاری", "refresh", "تازه‌سازی"), "refresh"),
    (("نمایش", "view", "مشاهده", "تاریخچه"), "view"),
    (("دانلود", "دریافت", "export", "خروجی"), "download"),
    (("آپلود", "بارگذاری فایل", "upload"), "upload"),
    (("مجوز", "دسترسی", "key", "permission"), "permissions"),
    (("پاک‌سازی", "پاکسازی", "clear", "restart"), "clear"),
    (("پرسنل جدید", "کاربر جدید", "add user", "new user"), "add_user"),
    (("انصراف", "لغو", "بستن", "close", "cancel"), "cancel"),
    (("افزودن", "جدید", "ایجاد", "add", "new", "create"), "add"),
    (("ذخیره", "تایید", "تأیید", "ثبت", "انتخاب", "save", "confirm",
      "ok", "submit", "اعمال"), "confirm"),
)


def _pill_icon_for(text, role, icon=None):
    """کلید آیکون را از icon صریح، متن دکمه یا نقش پیش‌فرض انتخاب می‌کند."""
    if icon:
        return icon
    t = str(text or "").lower()
    for words, key in _PILL_ICON_RULES:
        if any(w in t for w in words):
            return key
    return _PILL_ICON_BY_ROLE.get(role, "confirm")

# گزینه‌های قابل‌قبول برای AnimatedButton (tk.Label) — بقیه نادیده گرفته می‌شوند
_PILL_LABEL_KWARGS = ("state", "takefocus", "anchor", "justify",
                      "wraplength", "underline")


def pill_button(parent, text, kind=None, command=None, icon=None,
                height=34, **kwargs):
    """دکمهٔ گرد استاندارد برای اکشن‌های تایید/انصراف/افزودن با آیکون متحرک.

    - تایید/ذخیره/ثبت → سبز ``#10B981`` + ``approve_icon``
    - انصراف → قرمز ``#EF4444`` + ``reject_icon``
    - افزودن/جدید/ایجاد → آبی ``#3867E8`` + ``add.gif``

    ``kind`` می‌تواند ``confirm``/``cancel``/``add`` باشد؛ در غیر این صورت
    از روی متن دکمه تشخیص داده می‌شود. ``icon`` کلید ``ACTION_ICONS`` یا نام
    فایل را می‌تواند مشخص کند. اگر GIF/PNG پیدا نشود یا ساخت دکمه با
    ``AnimatedButton`` شکست بخورد، به دکمهٔ رنگی ساده fallback می‌شود.
    """
    role = _pill_kind(kind, text)
    color = PILL_COLORS[role]
    label = str(text or "")
    icon_key = _pill_icon_for(text, role, icon)
    filename = ACTION_ICONS.get(icon_key, icon_key)
    label_kwargs = {k: kwargs.pop(k) for k in list(kwargs)
                    if k in _PILL_LABEL_KWARGS}
    kwargs.pop("style", None)
    # CTkButton-only kwargs نباید به fallback برسند
    for k in ("fg_color", "hover_color", "text_color", "corner_radius",
              "border_width", "border_color", "image"):
        kwargs.pop(k, None)

    try:
        if _icon_path(filename) is not None:
            return AnimatedButton(
                parent, filename, text=label, command=command,
                size=(22, 22),
                bg=color, fg="#FFFFFF",
                font=fa(10, "bold"),
                padx=16, pady=max(4, (int(height) - 24) // 2),
                compound="left", cursor="hand2",
                **label_kwargs,
            )
    except Exception:
        pass

    # fallback: دکمهٔ رنگی ساده بدون انیمیشن
    return tk.Button(
        parent, text=label, command=command,
        bg=color, fg="#FFFFFF",
        activebackground=PILL_HOVER[role], activeforeground="#FFFFFF",
        relief="flat", bd=0,
        font=fa(10, "bold"),
        padx=18, pady=max(6, (int(height) - 20) // 2),
        cursor="hand2",
        **kwargs,
    )


def pill_confirm(parent, text="تایید", command=None, **kwargs):
    return pill_button(parent, text, kind="confirm", command=command,
                       **kwargs)


def pill_cancel(parent, text="انصراف", command=None, **kwargs):
    return pill_button(parent, text, kind="cancel", command=command,
                       **kwargs)


def pill_add(parent, text="افزودن", command=None, **kwargs):
    return pill_button(parent, text, kind="add", command=command,
                       **kwargs)

def style_entry(entry, palette="light"):
    p = premium_palette(palette)
    try:
        entry.configure(bg=p["card"], fg=p["text"], insertbackground=p["text"])
    except Exception:
        pass


# ==== آیکون‌های دکمه‌ها ====
# بعضی فایل‌های assets با نامشان هم‌خوان نیستند؛ این جدول بر اساس شکل واقعی
# تصویر، آیکون درست هر عمل را مشخص می‌کند.
ACTION_ICONS = {
    "confirm": "Confirm.gif",
    "cancel": "Cancel.gif",
    "add": "add.gif",
    "add_user": "add_user.gif",
    "edit": "edit.gif",
    "delete": "delete.gif",
    "refresh": "refresh.gif",
    "approve": "approve_icon.png",
    "reject": "reject_icon.png",
    "view": "view.png",
    "excel": "excel.png",
    "pdf": "pdf.png",
    "upload": "upload.png",
    "download": "download.gif",
    "stock_in": "in.gif",
    "stock_out": "out.gif",
    "permissions": "key.png",
    "clock": "clock.gif",
    "clear": "clear.png",
    "not_found": "not_found.gif",
}

_ICON_SIZE = (26, 26)


# ========================================================
# Safe after-job tracking
# ========================================================
# Tk keeps scheduled callbacks in the interpreter, not in the widget object.
# Destroying a widget does not cancel its pending jobs, so callbacks later run
# against a dead Tcl command and print "invalid command name". The tracker
# below owns every job scheduled through a widget and cancels all of them on
# <Destroy> or on application shutdown.
_ORIGINAL_AFTER = tk.Misc.after
_ORIGINAL_AFTER_IDLE = tk.Misc.after_idle
_ORIGINAL_AFTER_CANCEL = tk.Misc.after_cancel
_SAFE_AFTER_INSTALLED = False
_AFTER_TRACKERS = {}


class SafeAfter:
    """Track and cancel all ``after`` jobs belonging to one widget."""

    def __init__(self, widget):
        self.widget = widget
        self.jobs = {}
        self.closed = False
        try:
            widget.bind("<Destroy>", self._on_destroy, add="+")
        except tk.TclError:
            pass

    @classmethod
    def for_widget(cls, widget):
        tracker = _AFTER_TRACKERS.get(widget)
        if tracker is None or tracker.closed:
            tracker = cls(widget)
            _AFTER_TRACKERS[widget] = tracker
        return tracker

    def _on_destroy(self, event=None):
        if event is not None and getattr(event, "widget", None) is not self.widget:
            return
        self.cancel_all()
        self.closed = True
        _AFTER_TRACKERS.pop(self.widget, None)

    def _alive(self):
        if self.closed:
            return False
        try:
            return bool(self.widget.winfo_exists())
        except tk.TclError:
            return False

    def _schedule(self, delay, callback, args, idle=False):
        if not self._alive():
            return None
        holder = {"id": None}

        def runner():
            job_id = holder["id"]
            self.jobs.pop(job_id, None)
            if not self._alive():
                return
            callback(*args)

        try:
            if idle:
                job_id = _ORIGINAL_AFTER_IDLE(self.widget, runner)
            else:
                job_id = _ORIGINAL_AFTER(
                    self.widget, max(0, int(delay)), runner)
        except (tk.TclError, ValueError, RuntimeError):
            return None
        holder["id"] = job_id
        self.jobs[job_id] = callback
        return job_id

    def schedule(self, delay, callback, *args):
        return self._schedule(delay, callback, args)

    def schedule_idle(self, callback, *args):
        return self._schedule(0, callback, args, idle=True)

    def cancel(self, job_id):
        if not job_id:
            return
        self.jobs.pop(job_id, None)
        try:
            _ORIGINAL_AFTER_CANCEL(self.widget, job_id)
        except Exception:
            pass

    def cancel_all(self):
        for job_id in list(self.jobs):
            self.cancel(job_id)


def install_safe_after():
    """Install the tracking wrapper once for every Tk widget in the process."""
    global _SAFE_AFTER_INSTALLED
    if _SAFE_AFTER_INSTALLED:
        return
    _SAFE_AFTER_INSTALLED = True

    def tracked_after(widget, ms, func=None, *args):
        if func is None or isinstance(func, str):
            return _ORIGINAL_AFTER(widget, ms, func, *args)
        return SafeAfter.for_widget(widget).schedule(ms, func, *args)

    def tracked_after_idle(widget, func, *args):
        if isinstance(func, str):
            return _ORIGINAL_AFTER_IDLE(widget, func, *args)
        return SafeAfter.for_widget(widget).schedule_idle(func, *args)

    def tracked_after_cancel(widget, job_id):
        if job_id is None:
            return
        tracker = _AFTER_TRACKERS.get(widget)
        if tracker is not None:
            tracker.cancel(job_id)
            return
        try:
            _ORIGINAL_AFTER_CANCEL(widget, job_id)
        except Exception:
            pass

    tk.Misc.after = tracked_after
    tk.Misc.after_idle = tracked_after_idle
    tk.Misc.after_cancel = tracked_after_cancel


def cancel_all_after(widget=None):
    """Cancel jobs for one widget, or for every live widget in the process."""
    if widget is not None:
        tracker = _AFTER_TRACKERS.get(widget)
        if tracker is not None:
            tracker.cancel_all()
        return
    for tracker in list(_AFTER_TRACKERS.values()):
        tracker.cancel_all()


def _icon_path(filename):
    """آیکون را ابتدا از assets کنار پوشهٔ اجرا و سپس از مسیر برنامه می‌خواند."""
    raw = Path(str(filename).replace("\\", "/"))
    if raw.is_absolute():
        return raw if raw.exists() else None
    for base in (Path(os.getcwd()) / "assets", assets_dir()):
        path = base / raw
        if path.exists():
            return path
    return None


def _scale_to_fit(image, size):
    """تصویر را بدون کشیدگی داخل اندازهٔ دکمه جا می‌دهد و مرکز می‌کند."""
    width, height = image.size
    target_w, target_h = size
    if width <= 0 or height <= 0:
        return None
    scale = min(target_w / width, target_h / height)
    new_w = max(1, int(round(width * scale)))
    new_h = max(1, int(round(height * scale)))
    resized = image.resize((new_w, new_h), Image.LANCZOS)
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    canvas.alpha_composite(
        resized, ((target_w - new_w) // 2, (target_h - new_h) // 2))
    return canvas


def _fit_single(image, size):
    bbox = image.getbbox()
    if bbox is None:
        return None
    return _scale_to_fit(image.crop(bbox), size)


def _frame_delays(durations, total_ms=3000):
    """تأخیر فریم‌ها را طوری تنظیم می‌کند که کل انیمیشن در حداکثر total_ms تمام شود."""
    if not durations:
        return []
    native_total = sum(durations)
    if native_total <= total_ms:
        return list(durations)
    scale = total_ms / native_total
    return [max(16, int(duration * scale)) for duration in durations]


def _alpha_score(image):
    """میزان پوشش فریم را برمی‌گرداند تا کامل‌ترین فریم به‌عنوان حالت سکون انتخاب شود."""
    return sum(image.getchannel("A").histogram()[33:])


def _animation_frames(filename, size):
    """تمام فریم‌های قابل‌نمایش یک تصویر را در اندازهٔ خواسته‌شده برمی‌گرداند.

    فریم‌های کاملاً شفاف حذف می‌شوند. همهٔ فریم‌ها با یک کادر مشترک برش
    می‌خورند تا آیکون در دکمهٔ کوچک بزرگ و واضح دیده شود و نلرزد. ایندکس
    کامل‌ترین فریم هم برگردانده می‌شود تا دکمه در حالت سکون خالی یا نقطه نباشد.
    """
    path = _icon_path(ACTION_ICONS.get(filename, filename))
    if path is None:
        return [], [], 0
    try:
        with Image.open(path) as img:
            default_duration = int(img.info.get("duration") or 80)
            union = None
            durations = []
            for frame in ImageSequence.Iterator(img):
                bbox = frame.convert("RGBA").getbbox()
                if bbox is None:
                    continue
                union = bbox if union is None else (
                    min(union[0], bbox[0]), min(union[1], bbox[1]),
                    max(union[2], bbox[2]), max(union[3], bbox[3]),
                )
                duration = frame.info.get("duration") or default_duration
                durations.append(max(20, int(duration)))
            if union is None:
                return [], [], 0

            img.seek(0)
            frames = []
            scores = []
            for frame in ImageSequence.Iterator(img):
                rgba = frame.convert("RGBA")
                if rgba.getbbox() is None:
                    continue
                canvas = _scale_to_fit(rgba.crop(union), size)
                if canvas is not None:
                    frames.append(photo_image(canvas))
                    scores.append(_alpha_score(canvas))
            idle_index = 0
            if scores:
                threshold = max(scores) * 0.95
                idle_index = next(
                    (i for i, score in enumerate(scores)
                     if score >= threshold),
                    0,
                )
            return frames, durations, idle_index
    except Exception:
        return [], [], 0


def load_icon(filename, size=_ICON_SIZE):
    """عکس آیکون را برمی‌گرداند؛ برای GIF کامل‌ترین فریم به‌عنوان تصویر سکون."""
    path = _icon_path(ACTION_ICONS.get(filename, filename))
    if path is None:
        return None
    canvases = []
    scores = []
    try:
        with Image.open(path) as img:
            for frame in ImageSequence.Iterator(img):
                canvas = _fit_single(frame.convert("RGBA"), size)
                if canvas is None:
                    continue
                canvases.append(canvas)
                scores.append(_alpha_score(canvas))
    except Exception:
        return None
    if not canvases:
        return None
    threshold = max(scores) * 0.95
    index = next(
        (i for i, score in enumerate(scores) if score >= threshold), 0)
    return photo_image(canvases[index])


def _bind_on_button_animation(widget, frames, delays, idle_frame=None):
    """فریم‌های GIF را روی خود دکمه پخش می‌کند؛ هیچ لایه یا اورلی ساخته نمی‌شود."""
    if len(frames) < 2:
        return
    widget._em_anim_frames = frames
    idle = idle_frame if idle_frame is not None else frames[0]
    tracker = SafeAfter.for_widget(widget)

    def cancel_jobs():
        job = getattr(widget, "_em_anim_job", None)
        if job is not None:
            tracker.cancel(job)
            widget._em_anim_job = None

    def stop():
        widget._em_animating = False
        cancel_jobs()
        try:
            widget.configure(image=idle)
        except tk.TclError:
            pass
        pending_cmd = getattr(widget, "_em_pending_cmd", None)
        if pending_cmd is not None:
            widget._em_pending_cmd = None
            try:
                widget.configure(command=pending_cmd)
            except tk.TclError:
                pass
            try:
                pending_cmd()
            except Exception:
                pass

    def tick(index=0):
        if not getattr(widget, "_em_animating", False):
            return
        try:
            if not widget.winfo_exists():
                return
            widget.configure(image=frames[index])
            delay = delays[index] if index < len(delays) else 30
            if index + 1 < len(frames):
                widget._em_anim_job = tracker.schedule(
                    delay, lambda: tick(index + 1))
            else:
                widget._em_anim_job = tracker.schedule(delay, stop)
        except tk.TclError:
            widget._em_animating = False

    def on_press(_event=None):
        try:
            if str(widget.cget("state")) == "disabled":
                return
        except tk.TclError:
            return
        if getattr(widget, "_em_animating", False):
            return
        cancel_jobs()
        widget._em_animating = True
        try:
            cmd = widget.cget("command")
            if cmd:
                widget._em_pending_cmd = cmd
                widget.configure(command=lambda: None)
        except tk.TclError:
            pass
        tick(0)

    widget.bind("<Button-1>", on_press, add="+")
    widget.bind(
        "<Destroy>",
        lambda event: cancel_jobs() if event.widget is widget else None,
        add="+",
    )


def apply_icon(widget, icon, size=_ICON_SIZE):
    """text دکمه را با آیکون جایگزین می‌کند و مرجع عکس را نگه می‌دارد.

    اگر فایل آیکون موجود نباشد متن دکمه دست‌نخورده می‌ماند. انیمیشن GIF
    روی خود دکمه پخش می‌شود و هیچ کادر بزرگی وسط صفحه باز نمی‌شود.
    """
    filename = ACTION_ICONS.get(icon, icon)
    frames, durations, idle_index = _animation_frames(filename, size)
    if not frames:
        return False
    idle = frames[idle_index]
    try:
        widget.configure(image=idle, text="")
    except Exception:
        return False
    widget._icon_image = idle
    _bind_on_button_animation(
        widget, frames, _frame_delays(durations), idle)
    return True


class AnimatedButton(tk.Label):
    """دکمهٔ آیکونی؛ GIF هنگام کلیک روی خود دکمه (اندازهٔ کوچک) کامل پخش می‌شود."""

    PLAY_MS = 3000

    def __init__(self, parent, gif_filename, text="", command=None,
                 size=(24, 24), feedback_size=None,
                 feedback_duration=3000, feedback_enabled=True, **kwargs):
        install_safe_after()
        kwargs.setdefault("cursor", "hand2")
        kwargs.setdefault("compound", "left")
        kwargs.setdefault("bd", 0)
        kwargs.setdefault("highlightthickness", 0)
        kwargs.setdefault("padx", 4)
        kwargs.setdefault("pady", 4)
        kwargs.setdefault("takefocus", 0)
        super().__init__(parent, text=text, **kwargs)
        if "bg" not in kwargs:
            bg = None
            try:
                bg = parent.cget("background")
            except tk.TclError:
                pass
            if not bg:
                try:
                    bg = ttk.Style(self).lookup("TFrame", "background")
                except tk.TclError:
                    pass
            if bg:
                self.configure(bg=bg)
        if "fg" not in kwargs:
            try:
                fg = ttk.Style(self).lookup("TLabel", "foreground")
                if fg:
                    self.configure(fg=fg)
            except tk.TclError:
                pass

        self.command = command
        self.size = size
        self._source = gif_filename
        self.feedback_duration = feedback_duration
        self.feedback_enabled = feedback_enabled
        self.frames, durations, idle_index = _animation_frames(
            self._source, self.size)
        self._delays = _frame_delays(durations, self.PLAY_MS)
        self.idle_frame = (
            self.frames[idle_index] if self.frames else None)
        self.current_frame = 0
        self.animating = False
        self._pending_command = False
        self._job = None
        self._safe_after = SafeAfter.for_widget(self)

        if self.frames:
            self.configure(image=self.idle_frame)
            self.image = self.idle_frame

        self.bind("<Button-1>", self._on_click)
        self.bind("<Destroy>", self._on_destroy, add="+")
        self._setup_state_feedback()

    def _hex_is_dark(self, value):
        v = str(value or "").lstrip("#")
        if len(v) == 3:
            v = "".join(ch * 2 for ch in v)
        if len(v) != 6:
            return False
        try:
            r, g, b = (int(v[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            return False
        return (0.299 * r + 0.587 * g + 0.114 * b) < 140

    def _setup_state_feedback(self):
        """پس‌زمینهٔ hover/press برای شبیه‌سازی state دکمه‌های tk.Button."""
        try:
            base = str(self.cget("bg") or "")
        except tk.TclError:
            return
        if not base.startswith("#"):
            return
        self._base_bg = base
        target = "#FFFFFF" if self._hex_is_dark(base) else "#000000"
        self._hover_bg = _mix_hex(base, target, 0.14)
        self._press_bg = _mix_hex(base, target, 0.26)
        self._state_bg = base
        self._pressed = False
        self._hovered = False
        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        self.bind("<ButtonPress-1>", self._on_press, add="+")
        self.bind("<ButtonRelease-1>", self._on_release, add="+")

    def _apply_state_bg(self):
        if self._is_disabled():
            return
        bg = self._press_bg if self._pressed else (
            self._hover_bg if self._hovered else self._base_bg)
        try:
            self.configure(bg=bg)
        except tk.TclError:
            pass

    def _on_enter(self, _event=None):
        self._hovered = True
        self._apply_state_bg()

    def _on_leave(self, _event=None):
        self._hovered = False
        self._pressed = False
        self._apply_state_bg()

    def _on_press(self, _event=None):
        if self._is_disabled():
            return
        self._pressed = True
        self._apply_state_bg()

    def _on_release(self, _event=None):
        self._pressed = False
        self._apply_state_bg()

    def _is_disabled(self):
        try:
            return str(self.cget("state")) == "disabled"
        except tk.TclError:
            return True

    def _on_click(self, _event=None):
        if self._is_disabled():
            return
        if getattr(self, "animating", False):
            return
        if self.feedback_enabled and len(self.frames) >= 2:
            self._pending_command = True
            self._start_animation()
        else:
            self._run_command()

    def _start_animation(self):
        self._cancel_jobs()
        self.current_frame = 0
        if len(self.frames) < 2:
            self.animating = False
            if getattr(self, "_pending_command", False):
                self._pending_command = False
                self._run_command()
            return
        self.animating = True
        self._tick()

    def _tick(self):
        if not self.animating:
            return
        try:
            if not self.winfo_exists():
                return
            index = self.current_frame
            self.configure(image=self.frames[index])
            delay = (
                self._delays[index] if index < len(self._delays) else 30)
            if index + 1 < len(self.frames):
                self.current_frame = index + 1
                self._job = self._safe_after.schedule(delay, self._tick)
            else:
                self.current_frame = 0
                self._job = self._safe_after.schedule(delay, self.stop)
        except tk.TclError:
            self.animating = False

    def _run_command(self):
        if not self.command:
            return
        try:
            self.command()
        except Exception:
            self.stop()
            raise

    def _cancel_jobs(self):
        job = getattr(self, "_job", None)
        if job is None:
            return
        self._safe_after.cancel(job)
        self._job = None

    def stop(self):
        """انیمیشن را متوقف می‌کند و تصویر کامل حالت سکون را برمی‌گرداند."""
        self.animating = False
        self._cancel_jobs()
        self.current_frame = 0
        if self.idle_frame is not None:
            try:
                self.configure(image=self.idle_frame)
            except tk.TclError:
                pass
        if getattr(self, "_pending_command", False):
            self._pending_command = False
            self._run_command()

    def _on_destroy(self, event):
        if event.widget is not self:
            return
        self.animating = False
        self._cancel_jobs()

    def _on_destroy(self, event):
        if event.widget is not self:
            return
        self.animating = False
        self._cancel_jobs()


def icon_button(parent, icon, command=None, factory=None, text="",
                size=_ICON_SIZE, **kwargs):
    """دکمهٔ آیکونی؛ GIF روی خود دکمه پخش می‌شود و هیچ اورلی بزرگی ساخته نمی‌شود."""
    filename = ACTION_ICONS.get(icon, icon)
    kwargs.pop("style", None)
    kwargs.setdefault("cursor", "hand2")
    kwargs.setdefault("bd", 0)
    kwargs.setdefault("highlightthickness", 0)
    kwargs.setdefault("padx", 4)
    kwargs.setdefault("pady", 4)
    if _icon_path(filename) is None:
        return tk.Button(
            parent, text=text or icon, command=command, **kwargs)
    return AnimatedButton(
        parent, filename, text=text, command=command, size=size, **kwargs)


def refresh_button(parent, command=None, size=_ICON_SIZE, **kwargs):
    """دکمهٔ بروزرسانی؛ انیمیشن refresh.gif روی خود دکمه کامل پخش می‌شود."""
    return icon_button(
        parent, "refresh", command=command, size=size, **kwargs)