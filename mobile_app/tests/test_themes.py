import sys
from pathlib import Path

import pytest


MOBILE_APP_DIR = Path(__file__).resolve().parents[1]
if str(MOBILE_APP_DIR) not in sys.path:
    sys.path.insert(0, str(MOBILE_APP_DIR))

from core.settings import DARK_THEMES, THEMES
from electrocalc.config.themes import get_palette


WINDOWS_THEME_MAP = {
    "light": "windows_light",
    "dark": "windows_dark",
    "ocean": "windows_ocean",
    "forest": "windows_forest",
    "sunset": "windows_sunset",
    "midnight": "windows_midnight",
    "purple": "purple",
    "rose": "rose",
    "neon": "neon",
    "paper": "paper",
    "windows10_dark": "windows10_dark",
    "windows10_light": "windows10_light",
    "windows11_dark": "windows11_dark",
    "windows11_light": "windows11_light",
}

EXISTING_ANDROID_THEME_KEYS = {
    "light",
    "dark",
    "midnight",
    "emerald",
    "amber",
    "cobalt",
    "crimson",
    "slate",
    "violet",
    "forest",
    "sunset",
    "ocean",
    "cyberpunk",
    "oled",
}


def test_all_windows_themes_are_available_on_android():
    available = set(THEMES)
    assert set(WINDOWS_THEME_MAP.values()) <= available
    assert EXISTING_ANDROID_THEME_KEYS <= available

    required_colors = {"bg", "card", "accent", "text", "muted"}
    rgba_colors = {"bg", "card", "border", "accent", "accent_soft", "text", "muted"}
    for theme_key in WINDOWS_THEME_MAP.values():
        theme = THEMES[theme_key]
        assert required_colors <= set(theme)
        assert rgba_colors <= set(theme)
        for color_key in rgba_colors:
            color = theme[color_key]
            assert len(color) == 4
            assert all(0 <= channel <= 1 for channel in color)


def test_windows_dark_themes_use_dark_kivymd_style():
    assert {
        "neon",
        "windows_dark",
        "windows_midnight",
        "windows10_dark",
        "windows11_dark",
    } <= DARK_THEMES


def test_windows_palette_colors_match_android_variants():
    color_keys = {
        "bg",
        "card",
        "border",
        "accent",
        "accent_soft",
        "text",
        "muted",
    }
    for windows_key, android_key in WINDOWS_THEME_MAP.items():
        windows_palette = get_palette(windows_key)
        android_palette = THEMES[android_key]
        for color_key in color_keys:
            value = windows_palette[color_key].lstrip("#")
            expected = tuple(
                int(value[index:index + 2], 16) / 255
                for index in (0, 2, 4)
            ) + (1.0,)
            assert android_palette[color_key] == pytest.approx(expected)
