"""تست کامل بودن پالت همه‌ی تم‌ها."""

from electrocalc.config import themes
from electrocalc.ui.design_system import premium_palette


def test_all_themes_have_required_keys():
    for name in themes.get_names():
        palette = themes.get_palette(name)
        missing = [key for key in themes.REQUIRED_PALETTE_KEYS
                   if key not in palette]
        assert not missing, f"تم {name} کلیدهای جاافتاده دارد: {missing}"
        assert isinstance(palette["icons"], dict)
        for color_key in ("bg", "sidebar", "card", "border", "accent",
                          "text", "muted", "h_start", "h_end",
                          "success", "danger", "status_bar"):
            assert str(palette[color_key]).startswith("#"), (
                f"تم {name}: {color_key} رنگ hex نیست")


def test_unknown_theme_falls_back_light():
    palette = themes.get_palette("does_not_exist")
    for key in themes.REQUIRED_PALETTE_KEYS:
        assert key in palette


def test_premium_palette_accepts_dict_and_returns_copy():
    base = premium_palette("light")
    merged = premium_palette({"accent": "#123456"})
    assert merged["accent"] == "#123456"
    assert merged["bg"] == base["bg"]
    assert base["accent"] != "#123456"
