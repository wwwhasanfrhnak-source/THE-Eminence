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
        "bg": "#F4F1EA", "sidebar": "#FBF9F4", "card": "#FFFDF9",
        "surface_alt": "#EEE9DF", "border": "#E2DCD0",
        "accent": "#1F5C55", "accent_soft": "#E2EFEA",
        "accent_contrast": "#FFFFFF",
        "secondary": "#2F6E66", "active_bg": "#E8F1ED",
        "text": "#18211E", "muted": "#747F79",
        "h_start": "#143D38", "h_end": "#2F6E66",
        "success": "#2E8068", "success_soft": "#E3F1EB",
        "danger": "#B8574B", "danger_soft": "#F7E8E4",
        "warning": "#B07C35", "warning_soft": "#F7EFDE",
        "info": "#3E6D8C", "info_soft": "#E7EFF5",
        "status_bar": "#FBF9F4",
        "chart": ["#1F5C55", "#C7A15B", "#3E6D8C", "#2E8068",
                  "#B46A55", "#7C8C68", "#8A6F9E", "#5C7C89"],
        "icons": DEFAULT_ICONS,
    },
    "dark": {
        "name": "🌙  تاریک",
        "bg": "#0F1513", "sidebar": "#141C19", "card": "#18211E",
        "surface_alt": "#1E2925", "border": "#2A3833",
        "accent": "#6FC2B2", "accent_soft": "#1D3330",
        "accent_contrast": "#0B1512",
        "secondary": "#6FC2B2", "active_bg": "#22332E",
        "text": "#EDF4F0", "muted": "#96A59E",
        "h_start": "#0F332D", "h_end": "#1F5C55",
        "success": "#63C7A8", "success_soft": "#1A302A",
        "danger": "#E08074", "danger_soft": "#35211F",
        "warning": "#D8AE6A", "warning_soft": "#332A1D",
        "info": "#7EB3D4", "info_soft": "#1C2B33",
        "status_bar": "#141C19",
        "chart": ["#6FC2B2", "#D8B878", "#7EB3D4", "#63C7A8",
                  "#E0907F", "#A9BE8C", "#B39DCF", "#8FB4BF"],
        "icons": {
            **DEFAULT_ICONS,
            "home": "🌃", "dashboard": "🌙", "settings": "🔮",
        },
    },
    "ocean": {
        "name": "🌊  اقیانوس",
        "bg": "#f0f9ff", "sidebar": "#ffffff", "card": "#ffffff",
        "border": "#bae6fd", "accent": "#0284c7",
        "text": "#0c4a6e", "muted": "#0369a1",
        "h_start": "#0284c7", "h_end": "#06b6d4",
        "success": "#059669", "danger": "#dc2626",
        "status_bar": "#e0f2fe",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🌊", "projects": "⛵", "materials": "⚓",
            "ampacity": "🐟", "motor": "🚢", "settings": "🧭",
        },
    },
    "forest": {
        "name": "🌲  جنگل",
        "bg": "#f0fdf4", "sidebar": "#ffffff", "card": "#ffffff",
        "border": "#bbf7d0", "accent": "#15803d",
        "text": "#14532d", "muted": "#166534",
        "h_start": "#15803d", "h_end": "#22c55e",
        "success": "#15803d", "danger": "#dc2626",
        "status_bar": "#dcfce7",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🌳", "projects": "🌱", "materials": "🪵",
            "power": "🍃", "motor": "🌾", "settings": "🍀",
        },
    },
    "sunset": {
        "name": "🌅  غروب",
        "bg": "#fff7ed", "sidebar": "#ffffff", "card": "#ffffff",
        "border": "#fed7aa", "accent": "#ea580c",
        "text": "#7c2d12", "muted": "#9a3412",
        "h_start": "#ea580c", "h_end": "#f59e0b",
        "success": "#059669", "danger": "#dc2626",
        "status_bar": "#ffedd5",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🏜️", "power": "🌅", "motor": "🔥",
            "education": "📖", "settings": "☕",
        },
    },
    "purple": {
        "name": "💜  بنفش",
        "bg": "#faf5ff", "sidebar": "#ffffff", "card": "#ffffff",
        "border": "#e9d5ff", "accent": "#7c3aed",
        "text": "#3b0764", "muted": "#6b21a8",
        "h_start": "#7c3aed", "h_end": "#a855f7",
        "success": "#059669", "danger": "#dc2626",
        "status_bar": "#f3e8ff",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🏰", "dashboard": "🔮", "settings": "✨",
        },
    },
    "midnight": {
        "name": "🌃  نیمه‌شب",
        "bg": "#020617", "sidebar": "#0f172a", "card": "#1e293b",
        "border": "#334155", "accent": "#38bdf8",
        "text": "#e2e8f0", "muted": "#94a3b8",
        "h_start": "#0c4a6e", "h_end": "#0369a1",
        "success": "#4ade80", "danger": "#f87171",
        "status_bar": "#020617",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🌌", "dashboard": "⭐", "settings": "🌙",
        },
    },
    "rose": {
        "name": "🌹  رزگلد",
        "bg": "#fff1f2", "sidebar": "#ffffff", "card": "#ffffff",
        "border": "#fecdd3", "accent": "#e11d48",
        "text": "#881337", "muted": "#9f1239",
        "h_start": "#e11d48", "h_end": "#f472b6",
        "success": "#059669", "danger": "#dc2626",
        "status_bar": "#ffe4e6",
        "icons": {
            **DEFAULT_ICONS,
            "home": "🌸", "dashboard": "💖", "education": "🌷",
            "settings": "🎀",
        },
    },
    "paper": {
        "name": "☕  کاغذی",
        "bg": "#fefce8", "sidebar": "#fef9c3", "card": "#fffbeb",
        "border": "#fde68a", "accent": "#92400e",
        "text": "#451a03", "muted": "#78350f",
        "h_start": "#a16207", "h_end": "#ca8a04",
        "success": "#65a30d", "danger": "#dc2626",
        "status_bar": "#fef3c7",
        "icons": {
            **DEFAULT_ICONS,
            "home": "📜", "projects": "📓", "reports": "✏️",
            "education": "📚", "settings": "🖋️",
        },
    },
    "neon": {
        "name": "⚡  نئون",
        "bg": "#000000", "sidebar": "#0a0a0a", "card": "#111111",
        "border": "#1f1f1f", "accent": "#00ffff",
        "text": "#ffffff", "muted": "#808080",
        "h_start": "#00ffff", "h_end": "#ff00ff",
        "success": "#00ff00", "danger": "#ff0000",
        "status_bar": "#0a0a0a",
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
        "bg": "#f3f3f3", "sidebar": "#f9f9f9", "card": "#ffffff",
        "border": "#e5e5e5", "accent": "#0067c0",
        "text": "#1a1a1a", "muted": "#666666",
        "h_start": "#0067c0", "h_end": "#0078d4",
        "success": "#0f7b0f", "danger": "#c42b1c",
        "status_bar": "#f3f3f3",
        "icons": DEFAULT_ICONS,
    },
    "windows11_dark": {
        "name": "🪟  ویندوز ۱۱ (تیره)",
        "bg": "#202020", "sidebar": "#2b2b2b", "card": "#2d2d2d",
        "border": "#3a3a3a", "accent": "#4cc2ff",
        "text": "#ffffff", "muted": "#a0a0a0",
        "h_start": "#005fb8", "h_end": "#0078d4",
        "success": "#6ccb5f", "danger": "#ff99a4",
        "status_bar": "#202020",
        "icons": DEFAULT_ICONS,
    },

    # ============ ویندوز ۱۰ ============
    "windows10_light": {
        "name": "🪟  ویندوز ۱۰ (روشن)",
        "bg": "#f0f0f0", "sidebar": "#ffffff", "card": "#ffffff",
        "border": "#d1d1d1", "accent": "#0078d4",
        "text": "#000000", "muted": "#5a5a5a",
        "h_start": "#0078d4", "h_end": "#106ebe",
        "success": "#107c10", "danger": "#c42b1c",
        "status_bar": "#e6e6e6",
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
        "bg": "#1f1f1f", "sidebar": "#2d2d2d", "card": "#2d2d2d",
        "border": "#404040", "accent": "#4cc2ff",
        "text": "#ffffff", "muted": "#a0a0a0",
        "h_start": "#005a9e", "h_end": "#0078d4",
        "success": "#6ccb5f", "danger": "#ff99a4",
        "status_bar": "#1a1a1a",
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
        palette["warning"] = "#D8AE6A" if dark else "#B07C35"
    if "info" not in theme:
        palette["info"] = "#7EB3D4" if dark else "#3E6D8C"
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
        base = ["#6FC2B2", "#D8B878", "#7EB3D4", "#63C7A8",
                "#E0907F", "#A9BE8C", "#B39DCF", "#8FB4BF"] if dark else \
               ["#1F5C55", "#C7A15B", "#3E6D8C", "#2E8068",
                "#B46A55", "#7C8C68", "#8A6F9E", "#5C7C89"]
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