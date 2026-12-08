"""تنظیمات برنامه — ذخیره در پایگاه داده."""

from datetime import datetime
from electrocalc.auth import security
from electrocalc.data.database import get_connection
from electrocalc.core.zoom import clamp_zoom, zoom_setting_key


DEFAULTS = {
    "app_language": "fa",
    "app_theme": "light",
    "decimal_places": "2",
    "default_cos_phi": "0.9",
    "default_voltage": "220",
    "default_voltage_3ph": "380",
    "default_efficiency": "0.9",
    "backup_on_start": "0",
    "show_timer_admin": "0",
    "auto_lock_minutes": "0",
    "notify_new_reports": "1",
    "notify_new_expenses": "1",
    "notify_low_stock": "1",
    "scroll_mode": "always",
    "scroll_speed": "0.5",
}


def get_setting(key, default=None):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    if row:
        return row["value"]
    if default is not None:
        return default
    return DEFAULTS.get(key, "")


_PERSONAL_KEYS = {
    "app_theme", "app_language", "scroll_mode", "scroll_speed",
    "auto_lock_minutes",
}


def set_setting(key, value):
    zoom_key = key.startswith("ui_zoom:")
    actor_username = security.actor_username()
    if zoom_key and actor_username and key != zoom_setting_key(actor_username):
        raise PermissionError("نمی‌توانید بزرگ‌نمایی کاربر دیگری را تغییر دهید.")
    if key in _PERSONAL_KEYS:
        security.require("settings.personal")
    elif not zoom_key:
        security.require("settings.manage")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET value=excluded.value,
                                        updated_at=excluded.updated_at
    """, (key, str(value), datetime.now().isoformat()))
    conn.commit()
    conn.close()
    if key not in _PERSONAL_KEYS and not zoom_key:
        security.audit("settings_change", "setting", key,
                       f"تغییر تنظیم {key}")


def get_user_zoom(username, default="1.0"):
    return clamp_zoom(get_setting(zoom_setting_key(username), default))


def set_user_zoom(username, value):
    set_setting(zoom_setting_key(username), str(clamp_zoom(value)))


def get_float(key, default=0.0):
    try:
        return float(get_setting(key, str(default)))
    except (TypeError, ValueError):
        return float(default)


def get_int(key, default=0):
    try:
        return int(float(get_setting(key, str(default))))
    except (TypeError, ValueError):
        return int(default)


def decimal_places():
    return max(0, min(6, get_int("decimal_places", 2)))


def fmt(value, group=True):
    """قالب‌بندی عدد طبق تنظیم تعداد اعشار."""
    spec = f",.{decimal_places()}f" if group else f".{decimal_places()}f"
    return format(value, spec)


def get_all():
    result = dict(DEFAULTS)
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT key, value FROM app_settings")
    for r in cur.fetchall():
        result[r["key"]] = r["value"]
    conn.close()
    return result


def reset_all():
    security.require("settings.manage")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM app_settings")
    conn.commit()
    conn.close()
    security.audit("settings_change", "setting", None,
                   "بازنشانی همه تنظیمات")