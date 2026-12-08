"""تنظیمات و پوسته‌های Android، شامل پوسته‌های نسخه Windows."""

import sqlite3
from contextlib import closing
from datetime import datetime, timezone

DEFAULTS = {
    "app_language": "fa",
    "app_theme": "light",
    "decimal_places": "2",
    "default_cos_phi": "0.85",
    "default_voltage": "220",
    "default_voltage_3ph": "380",
    "default_efficiency": "0.90",
    "backup_on_start": "0",
    "show_timer_admin": "1",
    "auto_lock_minutes": "5",
    "notify_new_reports": "1",
    "notify_new_expenses": "1",
    "notify_low_stock": "1",
    "scroll_mode": "always",
    "scroll_speed": "0.5",
}

THEMES = {
    "light": {"name": "☀️ روشن", "bg": (0.957, 0.969, 0.988, 1), "card": (1.0, 1.0, 1.0, 1), "accent": (0.122, 0.361, 0.333, 1), "text": (0.094, 0.129, 0.118, 1), "muted": (0.455, 0.498, 0.475, 1)},
    "dark": {"name": "🌙 تاریک", "bg": (0.059, 0.082, 0.075, 1), "card": (0.094, 0.129, 0.118, 1), "border": (0.165, 0.220, 0.200, 1), "accent": (0.435, 0.761, 0.698, 1), "accent_soft": (0.114, 0.200, 0.188, 1), "text": (0.929, 0.957, 0.941, 1), "muted": (0.588, 0.647, 0.620, 1)},
    "midnight": {"name": "🌃 نیمه‌شب", "bg": (0.008, 0.024, 0.090, 1), "card": (0.059, 0.090, 0.165, 1), "border": (0.200, 0.255, 0.333, 1), "accent": (0.220, 0.741, 0.973, 1), "accent_soft": (0.141, 0.290, 0.396, 1), "text": (0.886, 0.910, 0.941, 1), "muted": (0.580, 0.639, 0.722, 1)},
    "emerald": {"name": "❇️ زمرد", "bg": (0.941, 0.992, 0.957, 1), "card": (1.0, 1.0, 1.0, 1), "accent": (0.020, 0.588, 0.412, 1), "text": (0.024, 0.176, 0.114, 1), "muted": (0.086, 0.400, 0.259, 1)},
    "amber": {"name": "🟧 کهربایی", "bg": (0.996, 0.976, 0.941, 1), "card": (1.0, 1.0, 1.0, 1), "accent": (0.851, 0.467, 0.024, 1), "text": (0.271, 0.110, 0.035, 1), "muted": (0.604, 0.282, 0.047, 1)},
    "cobalt": {"name": "🔷 کبالت", "bg": (0.937, 0.965, 1.0, 1), "card": (1.0, 1.0, 1.0, 1), "accent": (0.114, 0.388, 0.886, 1), "text": (0.118, 0.165, 0.314, 1), "muted": (0.224, 0.310, 0.549, 1)},
    "crimson": {"name": "🔴 یاقوتی", "bg": (1.0, 0.945, 0.949, 1), "card": (1.0, 1.0, 1.0, 1), "accent": (0.882, 0.114, 0.282, 1), "text": (0.302, 0.059, 0.114, 1), "muted": (0.624, 0.071, 0.224, 1)},
    "slate": {"name": "🩶 زغالی", "bg": (0.973, 0.980, 0.988, 1), "card": (1.0, 1.0, 1.0, 1), "accent": (0.282, 0.341, 0.420, 1), "text": (0.059, 0.090, 0.165, 1), "muted": (0.380, 0.455, 0.549, 1)},
    "violet": {"name": "💜 بنفش", "bg": (0.980, 0.961, 1.0, 1), "card": (1.0, 1.0, 1.0, 1), "accent": (0.486, 0.227, 0.929, 1), "text": (0.231, 0.027, 0.392, 1), "muted": (0.420, 0.129, 0.659, 1)},
    "forest": {"name": "🌲 جنگل", "bg": (0.941, 0.992, 0.957, 1), "card": (1.0, 1.0, 1.0, 1), "accent": (0.082, 0.502, 0.239, 1), "text": (0.078, 0.325, 0.176, 1), "muted": (0.086, 0.396, 0.204, 1)},
    "sunset": {"name": "🌅 غروب", "bg": (1.0, 0.969, 0.929, 1), "card": (1.0, 1.0, 1.0, 1), "accent": (0.918, 0.345, 0.047, 1), "text": (0.486, 0.176, 0.071, 1), "muted": (0.604, 0.204, 0.071, 1)},
    "ocean": {"name": "🌊 اقیانوس", "bg": (0.941, 0.976, 1.0, 1), "card": (1.0, 1.0, 1.0, 1), "accent": (0.008, 0.518, 0.780, 1), "text": (0.047, 0.290, 0.431, 1), "muted": (0.012, 0.412, 0.631, 1)},
    "cyberpunk": {"name": "🟨 سایبرپانک", "bg": (0.059, 0.059, 0.078, 1), "card": (0.118, 0.118, 0.157, 1), "border": (0.165, 0.165, 0.220, 1), "accent": (0.988, 0.847, 0.031, 1), "accent_soft": (0.180, 0.161, 0.043, 1), "text": (0.941, 0.941, 0.980, 1), "muted": (0.588, 0.588, 0.667, 1)},
    "oled": {"name": "⬛ مشکی خالص (OLED)", "bg": (0.0, 0.0, 0.0, 1), "card": (0.078, 0.078, 0.078, 1), "border": (0.137, 0.137, 0.137, 1), "accent": (0.220, 0.741, 0.973, 1), "accent_soft": (0.051, 0.173, 0.239, 1), "text": (1.0, 1.0, 1.0, 1), "muted": (0.549, 0.549, 0.549, 1)},
}

def _hex_rgba(value: str) -> tuple[float, float, float, float]:
    value = value.lstrip("#")
    if len(value) != 6:
        raise ValueError("کد رنگ باید شش رقم هگزادسیمال باشد.")
    channels = tuple(
        int(value[index:index + 2], 16) / 255 for index in (0, 2, 4)
    )
    return channels + (1.0,)


_WINDOWS_THEME_COLORS = {
    "windows_light": {
        "name": "🪟  روشن ویندوز", "bg": "#F4F1EA",
        "card": "#FFFDF9", "border": "#E2DCD0", "accent": "#1F5C55",
        "accent_soft": "#E2EFEA", "text": "#18211E", "muted": "#747F79",
    },
    "windows_dark": {
        "name": "🪟  تیره ویندوز", "bg": "#0F1513",
        "card": "#18211E", "border": "#2A3833", "accent": "#6FC2B2",
        "accent_soft": "#1D3330", "text": "#EDF4F0", "muted": "#96A59E",
    },
    "windows_ocean": {
        "name": "🪟  اقیانوس ویندوز", "bg": "#f0f9ff",
        "card": "#ffffff", "border": "#bae6fd", "accent": "#0284c7",
        "accent_soft": "#dceef7", "text": "#0c4a6e", "muted": "#0369a1",
    },
    "windows_forest": {
        "name": "🪟  جنگل ویندوز", "bg": "#f0fdf4",
        "card": "#ffffff", "border": "#bbf7d0", "accent": "#15803d",
        "accent_soft": "#deede4", "text": "#14532d", "muted": "#166534",
    },
    "windows_sunset": {
        "name": "🪟  غروب ویندوز", "bg": "#fff7ed",
        "card": "#ffffff", "border": "#fed7aa", "accent": "#ea580c",
        "accent_soft": "#fce8dd", "text": "#7c2d12", "muted": "#9a3412",
    },
    "windows_midnight": {
        "name": "🪟  نیمه‌شب ویندوز", "bg": "#020617",
        "card": "#1e293b", "border": "#334155", "accent": "#38bdf8",
        "accent_soft": "#244a65", "text": "#e2e8f0", "muted": "#94a3b8",
    },
    "purple": {
        "name": "💜  بنفش", "bg": "#faf5ff", "card": "#ffffff",
        "border": "#e9d5ff", "accent": "#7c3aed",
        "accent_soft": "#ede3fc", "text": "#3b0764", "muted": "#6b21a8",
    },
    "rose": {
        "name": "🌹  رزگلد", "bg": "#fff1f2", "card": "#ffffff",
        "border": "#fecdd3", "accent": "#e11d48",
        "accent_soft": "#fbdfe5", "text": "#881337", "muted": "#9f1239",
    },
    "paper": {
        "name": "☕  کاغذی", "bg": "#fefce8", "card": "#fffbeb",
        "border": "#fde68a", "accent": "#92400e",
        "accent_soft": "#f0e1cc", "text": "#451a03", "muted": "#78350f",
    },
    "neon": {
        "name": "⚡  نئون", "bg": "#000000", "card": "#111111",
        "border": "#1f1f1f", "accent": "#00ffff",
        "accent_soft": "#0d4545", "text": "#ffffff", "muted": "#808080",
    },
    "windows11_light": {
        "name": "🪟  ویندوز ۱۱ (روشن)", "bg": "#f3f3f3",
        "card": "#ffffff", "border": "#e5e5e5", "accent": "#0067c0",
        "accent_soft": "#dbeaf6", "text": "#1a1a1a", "muted": "#666666",
    },
    "windows11_dark": {
        "name": "🪟  ویندوز ۱۱ (تیره)", "bg": "#202020",
        "card": "#2d2d2d", "border": "#3a3a3a", "accent": "#4cc2ff",
        "accent_soft": "#344e5b", "text": "#ffffff", "muted": "#a0a0a0",
    },
    "windows10_light": {
        "name": "🪟  ویندوز ۱۰ (روشن)", "bg": "#f0f0f0",
        "card": "#ffffff", "border": "#d1d1d1", "accent": "#0078d4",
        "accent_soft": "#dbecf9", "text": "#000000", "muted": "#5a5a5a",
    },
    "windows10_dark": {
        "name": "🪟  ویندوز ۱۰ (تیره)", "bg": "#1f1f1f",
        "card": "#2d2d2d", "border": "#404040", "accent": "#4cc2ff",
        "accent_soft": "#344e5b", "text": "#ffffff", "muted": "#a0a0a0",
    },
}

for _theme_key, _palette in _WINDOWS_THEME_COLORS.items():
    THEMES[_theme_key] = {
        key: _hex_rgba(value) if key != "name" else value
        for key, value in _palette.items()
    }

DARK_THEMES = frozenset({
    "dark", "midnight", "cyberpunk", "oled", "neon",
    "windows_dark", "windows_midnight", "windows10_dark",
    "windows11_dark",
})


def get_setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    if row and row[0] is not None:
        return str(row[0])
    return default or DEFAULTS.get(key, "")


def set_setting(conn: sqlite3.Connection, key: str, value: str):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute(
        "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
        (key, str(value), now),
    )
    conn.commit()


def get_all_settings(conn: sqlite3.Connection) -> dict[str, str]:
    res = dict(DEFAULTS)
    for row in conn.execute("SELECT key, value FROM app_settings"):
        if row["key"] and row["value"] is not None:
            res[row["key"]] = str(row["value"])
    return res
