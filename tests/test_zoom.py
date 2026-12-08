import sqlite3
import tkinter as tk
from types import SimpleNamespace

import pytest
from PIL import Image

from electrocalc.core import settings
from electrocalc.core.zoom import (
    DEFAULT_ZOOM,
    MAX_ZOOM,
    MIN_ZOOM,
    clamp_zoom,
    zoom_percent,
    zoom_setting_key,
)
from electrocalc.ui import zoom as windows_zoom


class FakeTk:
    def __init__(self, scaling=1.25):
        self.scaling = scaling

    def call(self, *args):
        if args[:2] == ("image", "names"):
            return ()
        if len(args) == 2:
            return self.scaling
        self.scaling = float(args[2])
        return ""


class FakeRoot:
    def __init__(self):
        self.tk = FakeTk()
        self.bindings = {}

    def bind_all(self, sequence, callback, add=None):
        self.bindings[sequence] = callback
        return "binding-id"


def test_zoom_is_clamped_to_five_percent_steps():
    assert clamp_zoom(0) == MIN_ZOOM
    assert clamp_zoom(1.23) == 1.25
    assert clamp_zoom(2) == MAX_ZOOM
    assert clamp_zoom("invalid") == DEFAULT_ZOOM
    assert clamp_zoom(float("nan")) == DEFAULT_ZOOM
    assert zoom_percent(1.25) == 125


def test_zoom_setting_keys_are_separate_and_require_a_user():
    assert zoom_setting_key("alice") != zoom_setting_key("bob")
    with pytest.raises(ValueError):
        zoom_setting_key("")


def test_tk_zoom_updates_global_scaling_and_shortcuts(monkeypatch):
    root = FakeRoot()
    scaling_calls = []
    saved = []
    monkeypatch.setattr(
        windows_zoom.ctk,
        "set_widget_scaling",
        lambda value: scaling_calls.append(value),
    )
    monkeypatch.setattr(
        settings,
        "set_user_zoom",
        lambda username, value: saved.append((username, value)),
    )

    controller = windows_zoom.TkZoomController(root, "alice")
    assert root.tk.scaling == pytest.approx(1.25)
    assert controller.percent == 100
    for scale in (0.75, 1.0, 1.25, 1.5):
        controller.set_zoom(scale, persist=False)
        assert controller.scale == scale
        assert root.tk.scaling == pytest.approx(1.25 * scale)
    controller.set_zoom(1.0, persist=False)

    assert root.bindings["<Control-plus>"](None) == "break"
    assert controller.percent == 105
    assert root.tk.scaling == pytest.approx(1.25 * 1.05)

    assert root.bindings["<Control-MouseWheel>"](
        SimpleNamespace(delta=-120)
    ) == "break"
    assert controller.percent == 100

    assert root.bindings["<Control-0>"](None) == "break"
    assert controller.percent == 100
    assert saved == [
        ("alice", 1.05),
        ("alice", 1.0),
        ("alice", 1.0),
    ]
    assert scaling_calls[-1] == 1.0


def test_tk_photo_images_resize_in_place_with_zoom():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        pytest.skip(f"Tk display is unavailable: {exc}")

    try:
        photo = windows_zoom.photo_image(
            Image.new("RGBA", (20, 10), (255, 0, 0, 255)),
            master=root,
        )
        image = photo._PhotoImage__photo
        windows_zoom.set_photo_zoom(1.5)
        assert (image.width(), image.height()) == (30, 15)
        windows_zoom.set_photo_zoom(0.75)
        assert (image.width(), image.height()) == (15, 8)
    finally:
        windows_zoom.set_photo_zoom(1.0)
        root.destroy()


def test_photo_registry_drops_photos_from_destroyed_tk_root():
    """Login -> MainWindow handoff: photos of the destroyed root must be
    pruned instead of raising 'invalid command name pyimageN'."""
    try:
        first = tk.Tk()
        first.withdraw()
    except tk.TclError as exc:
        pytest.skip(f"Tk display is unavailable: {exc}")

    try:
        photo = windows_zoom.photo_image(
            Image.new("RGBA", (20, 10), (0, 255, 0, 255)), master=first)
        first.destroy()
        try:
            second = tk.Tk()
            second.withdraw()
        except tk.TclError:
            pytest.skip("a second Tk root is unavailable")
        try:
            assert photo in windows_zoom._photo_sources
            windows_zoom.set_photo_zoom(1.25, second)
            assert photo not in windows_zoom._photo_sources
        finally:
            windows_zoom.set_photo_zoom(1.0, second)
            second.destroy()
    finally:
        try:
            first.destroy()
        except tk.TclError:
            pass


def test_zoom_preference_round_trips_per_user(tmp_path, monkeypatch):
    database_path = tmp_path / "settings.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "CREATE TABLE app_settings ("
            "key TEXT PRIMARY KEY, value TEXT, updated_at TEXT)"
        )

    def connect():
        connection = sqlite3.connect(database_path)
        connection.row_factory = sqlite3.Row
        return connection

    monkeypatch.setattr(settings, "get_connection", connect)
    monkeypatch.setattr(settings.security, "actor_username", lambda: "alice")

    settings.set_user_zoom("alice", 1.53)

    assert settings.get_user_zoom("alice") == MAX_ZOOM
    assert settings.get_user_zoom("bob") == DEFAULT_ZOOM
    with pytest.raises(PermissionError):
        settings.set_user_zoom("bob", 1.25)
