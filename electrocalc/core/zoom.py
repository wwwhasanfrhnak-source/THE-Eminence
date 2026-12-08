"""Shared zoom limits and per-user preference keys."""

import math

MIN_ZOOM = 0.75
MAX_ZOOM = 1.50
DEFAULT_ZOOM = 1.00
ZOOM_STEP = 0.05


def clamp_zoom(value):
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return DEFAULT_ZOOM
    if not math.isfinite(numeric):
        return DEFAULT_ZOOM
    steps = round((numeric - MIN_ZOOM) / ZOOM_STEP)
    stepped = MIN_ZOOM + steps * ZOOM_STEP
    return round(max(MIN_ZOOM, min(MAX_ZOOM, stepped)), 2)


def zoom_setting_key(username):
    username = str(username or "").strip()
    if not username or len(username) > 128:
        raise ValueError("شناسه کاربر برای ذخیره بزرگ‌نمایی معتبر نیست.")
    return f"ui_zoom:{username}"


def zoom_percent(value):
    return int(round(clamp_zoom(value) * 100))
