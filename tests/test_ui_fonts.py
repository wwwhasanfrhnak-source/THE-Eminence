"""Smoke tests for the shared CustomTkinter typography helpers."""

import tkinter as tk

import pytest

from electrocalc.ui import ctk_ui, font_system


def test_ui_font_helpers_resolve_all_typography_roles():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        pytest.skip(f"Tk display is unavailable: {exc}")

    try:
        for family in (
            font_system.FONT_FA,
            font_system.FONT_EN,
            font_system.FONT_MONO,
        ):
            font = ctk_ui.ui_font(family, 11, "semibold")
            assert font.cget("size") == 11
            assert font.cget("family")

        assert ctk_ui.ui_font("Segoe UI Emoji", 12, "bold").cget("family") == (
            "Segoe UI Emoji"
        )

        for role in ("fa", "en", "mono"):
            font = ctk_ui.ui_role_font(role, 10, "bold")
            assert font.cget("size") == 10
            assert font.cget("weight") == "bold"
    finally:
        root.destroy()
