"""ابزارهای ظاهری مشترک بر پایه‌ی customtkinter — فقط لایه‌ی نمایش."""

import customtkinter as ctk

from electrocalc.ui import font_system
from electrocalc.ui.font_system import register_bundled_fonts

CARD_RADIUS = 16
CONTROL_RADIUS = 10


def configure_appearance(bg_color):
    ctk.set_appearance_mode("dark" if is_dark(bg_color) else "light")
    ctk.set_default_color_theme("blue")


def _rgb(color):
    color = color.lstrip("#")
    if len(color) == 3:
        color = "".join(ch * 2 for ch in color)
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def is_dark(color):
    try:
        r, g, b = _rgb(color)
    except (ValueError, AttributeError):
        return False
    return (0.299 * r + 0.587 * g + 0.114 * b) < 140


def mix(color_a, color_b, ratio):
    """ratio=0 → color_a، ratio=1 → color_b."""
    r1, g1, b1 = _rgb(color_a)
    r2, g2, b2 = _rgb(color_b)
    return "#{:02x}{:02x}{:02x}".format(
        round(r1 + (r2 - r1) * ratio),
        round(g1 + (g2 - g1) * ratio),
        round(b1 + (b2 - b1) * ratio),
    )


def soft_tint(color, palette, ratio=0.87):
    """رنگ پاستلی کارت؛ در تم تیره تیره‌تر مخلوط می‌شود تا خوانا بماند."""
    dark = is_dark(palette["bg"])
    base = palette["card"] if dark else "#FFFFFF"
    return mix(color, base, 0.82 if dark else ratio)


def ui_font(family, size=11, weight="normal"):
    """فونت CustomTkinter بر اساس نقش‌های مرکزی تایپوگرافی.

    Tk فقط ``normal``/``bold`` می پذیرد؛ بنابراین Medium و SemiBold به
    خانوادهٔ استاتیک همان فونت نگاشت می‌شوند.
    """
    role = {
        font_system.FONT_FA: "fa",
        font_system.FONT_EN: "en",
        font_system.FONT_MONO: "mono",
        "fa": "fa", "en": "en", "mono": "mono",
    }.get(family)
    resolved_weight = font_system.normalize_weight(weight)
    if role is None:
        # خانوادهٔ دلخواه (مثلاً Segoe UI Emoji) را حفظ می کنیم.
        return ctk.CTkFont(
            family=family, size=size,
            weight="bold" if resolved_weight in ("semibold", "bold") else "normal",
        )
    resolved_family, tk_weight = font_system.family_for(role, resolved_weight)
    return ctk.CTkFont(family=resolved_family, size=size, weight=tk_weight)


def ui_role_font(role="fa", size=11, weight="regular"):
    """میان‌بر ساخت فونت نقش‌محور برای CustomTkinter."""
    return font_system.ctk_font(role, size, weight)


register_bundled_fonts()
