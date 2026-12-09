"""تم‌های رنگی برنامه — ۱۴ تم + آیکون‌های اختصاصی."""
from electrocalc.ui.design_system import (
    _mix_hex, complete_palette, premium_palette,
)

# آیکون‌های پیش‌فرض
DEFAULT_ICONS = {
    "home": "🏠", "dashboard": "📊", "projects": "📁",
    "reports": "📝", "timesheet": "⏰", "materials": "🔧",
    "expenses": "💰", "files": "📎", "messages": "💬",
    "approvals": "✅", "education": "🎓",
    "ohm": "⚡", "power": "💡", "voltage": "📉",
    "ampacity": "🔌", "fuse": "🔒", "motor": "⚙️",
    "units": "🔄",
    "users": "👥", "company": "🏢", "backup": "💾",
    "audit": "📝", "health": "🛡️", "settings": "⚙️",
}


def readable_text(background, light="#FFFFFF", dark="#0B1512"):
    """متن خوانا (روشن/تیره) برای یک پس‌زمینه‌ی دلخواه."""
    return light if _is_dark(background) else dark


def _is_dark(hex_color):
    value = str(hex_color or "#FFFFFF").lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    try:
        r, g, b = (int(value[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return False
    return (0.299 * r + 0.587 * g + 0.114 * b) < 140


THEMES = {
    "light": {
        "name": "☀️  روشن",
        "bg": "#F4F6FB", "sidebar": "#FFFFFF", "card": "#FFFFFF",
        "surface_alt": "#F2F4FC", "border": "#C3C6D7",
        "accent": "#2563EB", "accent_soft": "#E8EEFE",
        "accent_contrast": "#FFFFFF",
        "secondary": "#00687A", "active_bg": "#E3EBFD",
        "text": "#131B2E", "muted": "#434655",
        "h_start": "#1D4ED8", "h_end": "#2563EB",
        "success": "#047857", "success_soft": "#D1FAE5",
        "danger": "#BA1A1A", "danger_soft": "#FFDAD6",
        "warning": "#9A3412", "warning_soft": "#FEF3C7",
        "info": "#00687A", "info_soft": "#E0F7FA",
        "status_bar": "#FFFFFF",
        "chart": ["#2563EB", "#06B6D4", "#047857", "#F59E0B",
                  "#BA1A1A", "#7C3AED", "#DB2777", "#0891B2"],
        "icons": DEFAULT_ICONS,
    },
    "dark": {
        "name": "🌙  تاریک",
        "bg": "#0B1326", "sidebar": "#060E20", "card": "#131B2E",
        "surface_alt": "#171F33", "border": "#2C354D",
        "accent": "#2563EB", "accent_soft": "#1E2C55",
        "accent_contrast": "#FFFFFF",
        "secondary": "#155E75", "active_bg": "#22345C",
        "text": "#DAE2FD", "muted": "#8D90A0",
        "h_start": "#618BFF", "h_end": "#2563EB",
        "success": "#34D399", "success_soft": "#064E3B",
        "danger": "#DC2626", "danger_soft": "#3D0C10",
        "warning": "#FBBF24", "warning_soft": "#3D2A10",
        "info": "#4CD7F6", "info_soft": "#0C3542",
        "status_bar": "#060E20",
        "chart": ["#618BFF", "#4CD7F6", "#34D399", "#FBBF24",
                  "#FF8A80", "#A78BFA", "#F472B6", "#2DD4BF"],
        "icons": {
            **DEFAULT_ICONS,
            "home": "🌃", "dashboard": "🌙", "settings": "🔮",
        },
    },
    "ocean": {
        "name": "🌊  اقیانوس",
        "bg": "#F4F6FB", "sidebar": "#FFFFFF", "card": "#FFFFFF",
        "surface_alt": "#F2F4FC", "border": "#C3C6D7",
        "accent": "#0369A1", "accent_soft": "#E0F2FE",
        "accent_contrast": "#FFFFFF",
        "secondary": "#075985", "active_bg": "#E0F2FE",
        "text": "#131B2E", "muted": "#434655",
        "h_start": "#0369A1", "h_end": "#06b6d4",
        "success": "#047857", "danger": "#BA1A1A",
        "status_bar": "#FFFFFF",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🌊", "projects": "⛵", "materials": "⚓",
            "ampacity": "🐟", "motor": "🚢", "settings": "🧭",
        },
    },
    "forest": {
        "name": "🌲  جنگل",
        "bg": "#F4F6FB", "sidebar": "#FFFFFF", "card": "#FFFFFF",
        "surface_alt": "#F2F4FC", "border": "#C3C6D7",
        "accent": "#15803d", "accent_soft": "#DCFCE7",
        "accent_contrast": "#FFFFFF",
        "secondary": "#166534", "active_bg": "#DCFCE7",
        "text": "#131B2E", "muted": "#434655",
        "h_start": "#15803d", "h_end": "#22c55e",
        "success": "#047857", "danger": "#BA1A1A",
        "status_bar": "#FFFFFF",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🌳", "projects": "🌱", "materials": "🪵",
            "power": "🍃", "motor": "🌾", "settings": "🍀",
        },
    },
    "sunset": {
        "name": "🌅  غروب",
        "bg": "#F4F6FB", "sidebar": "#FFFFFF", "card": "#FFFFFF",
        "surface_alt": "#F2F4FC", "border": "#C3C6D7",
        "accent": "#C2410C", "accent_soft": "#FFEDD5",
        "accent_contrast": "#FFFFFF",
        "secondary": "#9A3412", "active_bg": "#FFEDD5",
        "text": "#131B2E", "muted": "#434655",
        "h_start": "#C2410C", "h_end": "#EA580C",
        "success": "#047857", "danger": "#BA1A1A",
        "status_bar": "#FFFFFF",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🏜️", "power": "🌅", "motor": "🔥",
            "education": "📖", "settings": "☕",
        },
    },
    "purple": {
        "name": "💜  بنفش",
        "bg": "#F4F6FB", "sidebar": "#FFFFFF", "card": "#FFFFFF",
        "surface_alt": "#F2F4FC", "border": "#C3C6D7",
        "accent": "#7c3aed", "accent_soft": "#F3E8FF",
        "accent_contrast": "#FFFFFF",
        "secondary": "#6D28D9", "active_bg": "#F3E8FF",
        "text": "#131B2E", "muted": "#434655",
        "h_start": "#7c3aed", "h_end": "#a855f7",
        "success": "#047857", "danger": "#BA1A1A",
        "status_bar": "#FFFFFF",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🏰", "dashboard": "🔮", "settings": "✨",
        },
    },
    "midnight": {
        "name": "🌃  نیمه‌شب",
        "bg": "#0B1326", "sidebar": "#060E20", "card": "#131B2E",
        "surface_alt": "#171F33", "border": "#2C354D",
        "accent": "#38bdf8", "accent_soft": "#0C3542",
        "accent_contrast": "#0B1326",
        "secondary": "#0EA5E9", "active_bg": "#16324A",
        "text": "#DAE2FD", "muted": "#8D90A0",
        "h_start": "#0c4a6e", "h_end": "#0369a1",
        "success": "#34D399", "danger": "#DC2626",
        "status_bar": "#060E20",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🌌", "dashboard": "⭐", "settings": "🌙",
        },
    },
    "rose": {
        "name": "🌹  رزگلد",
        "bg": "#F4F6FB", "sidebar": "#FFFFFF", "card": "#FFFFFF",
        "surface_alt": "#F2F4FC", "border": "#C3C6D7",
        "accent": "#BE123C", "accent_soft": "#FFE4E6",
        "accent_contrast": "#FFFFFF",
        "secondary": "#9F1239", "active_bg": "#FFE4E6",
        "text": "#131B2E", "muted": "#434655",
        "h_start": "#BE123C", "h_end": "#F472B6",
        "success": "#047857", "danger": "#BA1A1A",
        "status_bar": "#FFFFFF",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🌸", "dashboard": "💖", "education": "🌷",
            "settings": "🎀",
        },
    },
    "paper": {
        "name": "☕  کاغذی",
        "bg": "#F4F6FB", "sidebar": "#FFFFFF", "card": "#FFFFFF",
        "surface_alt": "#F2F4FC", "border": "#C3C6D7",
        "accent": "#92400e", "accent_soft": "#FEF3C7",
        "accent_contrast": "#FFFFFF",
        "secondary": "#B45309", "active_bg": "#FEF3C7",
        "text": "#131B2E", "muted": "#434655",
        "h_start": "#a16207", "h_end": "#ca8a04",
        "success": "#047857", "danger": "#BA1A1A",
        "status_bar": "#FFFFFF",
        "icons": {
            **DEFAULT_ICONS,
            "home": "📜", "projects": "📓", "reports": "✏️",
            "education": "📚", "settings": "🖋️",
        },
    },
    "neon": {
        "name": "⚡  نئون",
        "bg": "#0B1326", "sidebar": "#060E20", "card": "#131B2E",
        "surface_alt": "#171F33", "border": "#2C354D",
        "accent": "#00ffff", "accent_soft": "#0C3542",
        "accent_contrast": "#001B1B",
        "secondary": "#22D3EE", "active_bg": "#16324A",
        "text": "#DAE2FD", "muted": "#8D90A0",
        "h_start": "#00ffff", "h_end": "#ff00ff",
        "success": "#34D399", "danger": "#DC2626",
        "status_bar": "#060E20",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🏚️", "dashboard": "📈", "projects": "🗂️",
            "reports": "📄", "timesheet": "⏱️", "materials": "🔩",
            "expenses": "💵", "files": "📑", "messages": "📨",
            "approvals": "☑️", "education": "📕",
            "voltage": "⚡", "fuse": "🔐", "motor": "🛞",
            "units": "♻️", "users": "👤", "company": "🏛️",
            "backup": "💿", "audit": "📜", "health": "❤️",
            "settings": "🔧",
        },
    },

    # ============ ویندوز ۱۱ ============
    "windows11_light": {
        "name": "🪟  ویندوز ۱۱ (روشن)",
        "bg": "#F4F6FB", "sidebar": "#FFFFFF", "card": "#FFFFFF",
        "surface_alt": "#F2F4FC", "border": "#C3C6D7",
        "accent": "#2563EB", "accent_soft": "#E8EEFE",
        "accent_contrast": "#FFFFFF",
        "secondary": "#00687A", "active_bg": "#E3EBFD",
        "text": "#131B2E", "muted": "#434655",
        "h_start": "#1D4ED8", "h_end": "#2563EB",
        "success": "#047857", "danger": "#BA1A1A",
        "status_bar": "#FFFFFF",
        "icons": DEFAULT_ICONS,
    },
    "windows11_dark": {
        "name": "🪟  ویندوز ۱۱ (تیره)",
        "bg": "#0B1326", "sidebar": "#060E20", "card": "#131B2E",
        "surface_alt": "#171F33", "border": "#2C354D",
        "accent": "#2563EB", "accent_soft": "#1E2C55",
        "accent_contrast": "#FFFFFF",
        "secondary": "#155E75", "active_bg": "#22345C",
        "text": "#DAE2FD", "muted": "#8D90A0",
        "h_start": "#618BFF", "h_end": "#2563EB",
        "success": "#34D399", "danger": "#DC2626",
        "status_bar": "#060E20",
        "icons": DEFAULT_ICONS,
    },

    # ============ ویندوز ۱۰ ============
    "windows10_light": {
        "name": "🪟  ویندوز ۱۰ (روشن)",
        "bg": "#F4F6FB", "sidebar": "#FFFFFF", "card": "#FFFFFF",
        "surface_alt": "#F2F4FC", "border": "#C3C6D7",
        "accent": "#2563EB", "accent_soft": "#E8EEFE",
        "accent_contrast": "#FFFFFF",
        "secondary": "#00687A", "active_bg": "#E3EBFD",
        "text": "#131B2E", "muted": "#434655",
        "h_start": "#1D4ED8", "h_end": "#2563EB",
        "success": "#047857", "danger": "#BA1A1A",
        "status_bar": "#FFFFFF",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🏠", "dashboard": "📊", "projects": "📂",
            "reports": "📋", "timesheet": "🕒", "materials": "🧰",
            "expenses": "💳", "files": "🗂️", "messages": "✉️",
            "approvals": "✔️", "education": "🎓",
            "ohm": "⚡", "power": "🔌", "voltage": "📊",
            "ampacity": "🔌", "fuse": "🔒", "motor": "⚙️",
            "units": "🔄",
            "users": "👤", "company": "🏢", "backup": "💾",
            "audit": "📋", "health": "💚", "settings": "⚙️",
        },
    },
    "windows10_dark": {
        "name": "🪟  ویندوز ۱۰ (تیره)",
        "bg": "#0B1326", "sidebar": "#060E20", "card": "#131B2E",
        "surface_alt": "#171F33", "border": "#2C354D",
        "accent": "#2563EB", "accent_soft": "#1E2C55",
        "accent_contrast": "#FFFFFF",
        "secondary": "#155E75", "active_bg": "#22345C",
        "text": "#DAE2FD", "muted": "#8D90A0",
        "h_start": "#618BFF", "h_end": "#2563EB",
        "success": "#34D399", "danger": "#DC2626",
        "status_bar": "#060E20",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🏡", "dashboard": "📈", "projects": "🗂️",
            "reports": "📄", "timesheet": "⏱️", "materials": "🔩",
            "expenses": "💰", "files": "📁", "messages": "📨",
            "approvals": "✅", "education": "📚",
            "ohm": "⚡", "power": "💡", "voltage": "📉",
            "ampacity": "🔌", "fuse": "🔐", "motor": "🛞",
            "units": "🔃",
            "users": "👥", "company": "🏛️", "backup": "💿",
            "audit": "📜", "health": "❤️", "settings": "🔧",
        },
    },
}


REQUIRED_PALETTE_KEYS = (
    "name", "bg", "sidebar", "card", "border", "accent", "text",
    "muted", "h_start", "h_end", "success", "danger", "status_bar",
    "secondary", "active_bg", "icons",
)


def get_palette(name):
    """پالت تم را از تعریف تم + پایه‌ی طراحی می‌سازد؛ هیچ کلیدی جا نمی‌ماند."""
    theme = THEMES.get(name, THEMES["light"])
    palette = premium_palette(name)
    palette.update(theme)
    dark = _is_dark(palette["bg"])

    # رنگ‌های مشتق‌شده برای تم‌های قدیمی/سفارشی که توکن‌های کامل ندارند.
    if "accent_soft" not in theme:
        palette["accent_soft"] = _mix_hex(
            palette["accent"], palette["card"], 0.78 if dark else 0.86)
    if "surface_alt" not in theme:
        palette["surface_alt"] = _mix_hex(
            palette["bg"], palette["card"], 0.45)
    # توکن‌هایی که پالت پایه ممکن است از تم روشن قرض داده باشد باید از
    # رنگ‌های همین تم ساخته شوند، وگرنه مثلاً بلوک روشن روی تم تاریک می‌افتد.
    if "warning" not in theme:
        palette["warning"] = "#FBBF24" if dark else "#9A3412"
    if "info" not in theme:
        palette["info"] = "#4CD7F6" if dark else "#00687A"
    for role in ("success", "danger", "warning", "info"):
        color = palette.get(role)
        if color and f"{role}_soft" not in theme:
            palette[f"{role}_soft"] = _mix_hex(
                color, palette["card"], 0.80 if dark else 0.88)
    if "accent_contrast" not in theme:
        palette["accent_contrast"] = readable_text(palette["accent"])
    if "secondary" not in theme:
        palette["secondary"] = theme.get("h_end") or palette["accent"]
    if "active_bg" not in theme:
        palette["active_bg"] = palette["accent_soft"]
    if "status_bar" not in theme:
        palette["status_bar"] = theme.get("sidebar") or palette["bg"]
    if "chart" not in theme:
        base = ["#618BFF", "#4CD7F6", "#34D399", "#FBBF24",
                "#FF8A80", "#A78BFA", "#F472B6", "#2DD4BF"] if dark else \
               ["#2563EB", "#06B6D4", "#047857", "#F59E0B",
                "#BA1A1A", "#7C3AED", "#DB2777", "#0891B2"]
        palette["chart"] = [palette["accent"]] + base[1:]

    palette.setdefault("accent_contrast", "#0B1512" if dark else "#FFFFFF")
    palette.setdefault("name", theme.get("name", name))
    palette.setdefault("icons", DEFAULT_ICONS)
    palette.setdefault("status_bar", palette.get("bg", "#FFFFFF"))
    palette.setdefault("secondary", palette["h_end"])
    palette.setdefault("active_bg", palette.get("accent_soft", palette["card"]))
    return complete_palette(palette)


def get_names():
    return list(THEMES.keys())


def get_icons(name):
    """آیکون‌های تم رو برمی‌گردونه."""
    return get_palette(name).get("icons", DEFAULT_ICONS)


_ACTIVE_NAME = "light"


def active_palette():
    """پالت تم فعال برنامه؛ برای اجزایی که به app دسترسی ندارند."""
    return get_palette(_ACTIVE_NAME)


def apply_to_constants(name):
    global _ACTIVE_NAME
    _ACTIVE_NAME = name if name in THEMES else "light"
    from electrocalc.config import constants as C
    t = get_palette(name)
    C.COLOR_BG = t["bg"]
    C.COLOR_HEADER_BG = t["h_start"]
    C.COLOR_HEADER_FG = "#ffffff"
    C.COLOR_ACCENT = t["accent"]
    C.COLOR_TEXT = t["text"]
    C.COLOR_MUTED = t["muted"]
    C.COLOR_SUCCESS = t["success"]
    C.COLOR_DANGER = t["danger"]
    C.COLOR_TAB_BG = t["card"]
    C.COLOR_BORDER = t["border"]