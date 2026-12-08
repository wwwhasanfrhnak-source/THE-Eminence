"""Smoke tests for the Payroll Tkinter tab on an isolated database."""

import tkinter as tk

import pytest

from electrocalc.ui.tabs.payroll_tab import PayrollTab


PALETTE = {
    "bg": "#F4F1EA",
    "card": "#FFFFFF",
    "surface_alt": "#F8F6F1",
    "text": "#1F2937",
    "muted": "#6B7280",
    "border": "#E5E7EB",
    "accent": "#2563EB",
    "accent_contrast": "#FFFFFF",
    "success": "#10B981",
    "warning": "#F59E0B",
    "danger": "#EF4444",
    "info": "#06B6D4",
}


class _App:
    def __init__(self, permissions=None):
        self.palette = PALETTE
        self.current_user = {"username": "root", "role": "admin", "is_superadmin": 1}
        self._permissions = permissions

    def has_permission(self, permission):
        if self._permissions is None:
            return True
        return permission in self._permissions


def _make_tab(permissions=None):
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        pytest.skip(f"Tk display is unavailable: {exc}")
    app = _App(permissions)
    tab = PayrollTab(root, app)
    tab.pack(fill="both", expand=True)
    root.update_idletasks()
    return root, tab


def test_payroll_tab_builds_all_subtabs_for_admin():
    root, tab = _make_tab(None)
    try:
        for key in ("runs", "employees", "attendance", "loans", "leave", "rules", "reports", "settings"):
            tab._switch_sub_tab(key)
            root.update_idletasks()
        assert tab.btn_new_run.winfo_exists()
        assert tab.btn_new_emp.winfo_exists()
        assert tab._can("payroll.rules.manage") is True
        assert tab._can("payroll.attendance.manage") is True
    finally:
        root.destroy()


def test_payroll_tab_hides_management_actions_without_permissions():
    root, tab = _make_tab({"payroll.view"})
    try:
        assert tab._can("payroll.create") is False
        assert tab._can("payroll.employees.manage") is False
        assert tab._can("payroll.rules.manage") is False
        assert tab._can("payroll.attendance.manage") is False
        assert tab._can("payroll.settings") is False
        assert tab._can("payroll.leave.manage") is False
        # view-only user still has the tab shell and read-only lists.
        assert tab.slips_tree.winfo_exists()
        assert tab.emp_tree.winfo_exists()
        assert tab.rules_tree.winfo_exists()
        assert tab.att_tree.winfo_exists()
    finally:
        root.destroy()
