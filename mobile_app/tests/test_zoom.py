import sys
import sqlite3
from pathlib import Path

import pytest

MOBILE_APP_DIR = str(Path(__file__).resolve().parents[1])
if MOBILE_APP_DIR not in sys.path:
    sys.path.insert(0, MOBILE_APP_DIR)

from kivy.uix.screenmanager import ScreenManager

from core.settings import get_setting, set_setting
from core.zoom import (
    ZoomViewport,
    unscale_point,
    zoomed_viewport_size,
)
from electrocalc.core.zoom import DEFAULT_ZOOM, zoom_setting_key


def test_zoomed_viewport_keeps_window_size_and_adds_scrollable_area():
    assert zoomed_viewport_size(800, 600, 0.75) == (800, 600)
    assert zoomed_viewport_size(800, 600, 1.0) == (800, 600)
    assert zoomed_viewport_size(800, 600, 1.5) == (1200, 900)


def test_zoom_touch_mapping_is_inverse_of_visual_scale():
    assert unscale_point((300, 240), (100, 80), 1.5) == pytest.approx(
        (233.33333333333334, 186.66666666666666)
    )
    assert unscale_point((300, 240), (100, 80), 1.0) == (300, 240)


def test_zoom_viewport_preserves_window_size_and_scrolls_overflow():
    viewport = ZoomViewport(ScreenManager())
    viewport.size = (800, 600)
    viewport._on_viewport_size()

    for scale, expected_size in (
        (0.75, (800, 600)),
        (1.0, (800, 600)),
        (1.25, (1000, 750)),
        (1.5, (1200, 900)),
    ):
        viewport.set_zoom(scale)
        assert viewport.content.size == pytest.approx(expected_size)
        assert viewport.content.screen_manager.size == pytest.approx(
            (800, 600)
        )
        assert viewport.do_scroll_x is (scale > 1.0)
        assert viewport.do_scroll_y is (scale > 1.0)


def test_mobile_zoom_setting_uses_a_per_user_database_key():
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE app_settings ("
        "key TEXT PRIMARY KEY, value TEXT, updated_at TEXT)"
    )

    set_setting(connection, zoom_setting_key("alice"), "1.25")
    assert get_setting(connection, zoom_setting_key("alice")) == "1.25"
    assert get_setting(
        connection, zoom_setting_key("bob"), str(DEFAULT_ZOOM)
    ) == str(DEFAULT_ZOOM)
    connection.close()
