"""نقطه ورود برنامه THE Eminence."""

import os
import sys
import traceback
from datetime import datetime
import ctypes
import tkinter as tk
from tkinter import messagebox

from electrocalc.utils.paths import assets_dir, data_dir


# ========================================================
# Import همه ماژول‌ها (برای pyinstaller — هیچوقت اجرا نمیشه)
# ========================================================
if False:
    # تب‌های اصلی
    from electrocalc.ui.tabs import home_tab
    from electrocalc.ui.tabs import calendar_tab
    from electrocalc.ui.tabs import projects_tab
    from electrocalc.ui.tabs import reports_tab
    from electrocalc.ui.tabs import timesheet_tab
    from electrocalc.ui.tabs import materials_tab
    from electrocalc.ui.tabs import expenses_tab
    from electrocalc.ui.tabs import files_tab
    from electrocalc.ui.tabs import requests_tab
    from electrocalc.ui.tabs import calculator_tab
    from electrocalc.ui.tabs import scientific_tab
    from electrocalc.ui.tabs import dashboard_tab
    from electrocalc.ui.tabs import performance_tab
    from electrocalc.ui.tabs import finance_tab
    from electrocalc.ui.tabs import invoices_tab
    from electrocalc.ui.tabs import warehouse_tab
    from electrocalc.ui.tabs import approvals_tab
    from electrocalc.ui.tabs import customers_tab
    from electrocalc.ui.tabs import users_tab
    from electrocalc.ui.tabs import company_tab
    from electrocalc.ui.tabs import backup_tab
    from electrocalc.ui.tabs import audit_tab
    from electrocalc.ui.tabs import health_tab
    from electrocalc.ui.tabs import settings_tab
    from electrocalc.ui.tabs import sync_tab

    # ماشین حساب‌های ویژه
    from electrocalc.ui.tabs import ohm_tab
    from electrocalc.ui.tabs import power_tab
    from electrocalc.ui.tabs import voltage_drop_tab
    from electrocalc.ui.tabs import ampacity_tab
    from electrocalc.ui.tabs import fuse_tab
    from electrocalc.ui.tabs import motor_tab
    from electrocalc.ui.tabs import motor_advanced_tab
    from electrocalc.ui.tabs import star_delta_tab
    from electrocalc.ui.tabs import rlc_tab
    from electrocalc.ui.tabs import units_tab

    # مدیریت
    from electrocalc.ui.tabs import management_tabs

    # هسته
    from electrocalc.core import ohm
    from electrocalc.core import power
    from electrocalc.core import voltage_drop
    from electrocalc.core import ampacity
    from electrocalc.core import fuse
    from electrocalc.core import motor
    from electrocalc.core import motor_advanced
    from electrocalc.core import star_delta
    from electrocalc.core import rlc
    from electrocalc.core import units


# ========================================================
# Error Logging
# ========================================================
def _log_error(exc_type, exc_value, exc_tb):
    try:
        err_file = data_dir() / "error.log"

        with open(err_file, "a", encoding="utf-8") as f:
            f.write("=" * 60 + "\n")
            f.write(f"Time: {datetime.now()}\n")
            f.write(f"Type: {exc_type.__name__}\n")
            f.write(f"Value: {exc_value}\n")
            f.write("-" * 60 + "\n")
            traceback.print_exception(exc_type, exc_value, exc_tb, file=f)
            f.write("\n\n")
    except Exception:
        pass

    traceback.print_exception(exc_type, exc_value, exc_tb)


sys.excepthook = _log_error


# ========================================================
# App ID
# ========================================================
try:
    myappid = 'theeminence.electrocalc.0.1.0'
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
except Exception:
    pass


# ========================================================
# Auto-update (apply a previously prepared package)
# ========================================================
def _apply_pending_update_on_start():
    """اعمال بسته آماده‌شده قبل از ایمپورت UI؛ خطا مانع اجرای برنامه نمی‌شود."""
    try:
        from electrocalc.core.updater import apply_pending_update
        result = apply_pending_update()
    except Exception as e:
        _log_error(type(e), e, e.__traceback__)
        return

    if result and result.get("restart_required"):
        try:
            os.execv(sys.executable, [sys.executable, *sys.argv])
        except Exception as e:
            _log_error(type(e), e, e.__traceback__)


def _apply_pending_restore_on_start():
    """اعمال فایل اطلاعات واردشده از راه دور قبل از init_db."""
    try:
        from electrocalc.core import backup as backup_module
        backup_module.apply_pending_restore()
    except Exception as e:
        _log_error(type(e), e, e.__traceback__)


# ========================================================
# Open mode (no login) — برای نسخه آزمایشی/کاربران جدید
# ========================================================
def _open_mode_enabled():
    """حالت بدون ورود: فایل OPEN_MODE کنار برنامه یا متغیر محیطی."""
    try:
        from electrocalc.utils.paths import app_dir
        if (app_dir() / "OPEN_MODE").is_file():
            return True
    except Exception:
        pass
    return os.environ.get("ELECTROCALC_OPEN_MODE", "").strip().lower() \
        in ("1", "true", "yes")


def _open_mode_login():
    """ورود خودکار بدون رمز؛ کاربر محلی superadmin ساخته/به‌روز می‌شود."""
    import secrets
    from electrocalc.utils.paths import data_dir
    from electrocalc.data.database import get_connection
    from electrocalc.auth import sessions
    from electrocalc.auth.users import hash_password

    key_file = data_dir() / "open_mode.key"
    try:
        password = key_file.read_text(encoding="utf-8").strip()
    except OSError:
        password = ""
    if len(password) < 8:
        password = secrets.token_urlsafe(24)
        try:
            key_file.write_text(password, encoding="utf-8")
        except OSError:
            pass

    now = datetime.now().isoformat()
    conn = get_connection()
    try:
        exists = conn.execute(
            "SELECT 1 FROM users WHERE username = 'local'").fetchone()
        if exists:
            conn.execute(
                "UPDATE users SET password_hash = ?, active = 1, "
                "account_status = 'active', is_superadmin = 1, "
                "updated_at = ? WHERE username = 'local'",
                (hash_password(password), now))
        else:
            conn.execute(
                "INSERT INTO users (username, password_hash, full_name, "
                "role, active, account_status, platform_windows, "
                "platform_android, is_superadmin, permissions_version, "
                "created_at, updated_at) "
                "VALUES ('local', ?, 'کاربر محلی', 'admin', 1, 'active', "
                "1, 1, 1, 1, ?, ?)",
                (hash_password(password), now, now))
        conn.commit()
    finally:
        conn.close()

    try:
        device_id = sessions.get_device_identity()
    except Exception:
        device_id = ""
    result = sessions.start_login(
        "local", password, platform="windows",
        device_id=device_id, device_name="OpenMode",
        ip_address="127.0.0.1",
    )
    if not result:
        raise RuntimeError("ساخت نشست کاربر محلی ناموفق بود.")
    user = dict(result["user"])
    user["session_token"] = result["token"]
    user["session_id"] = result["session_id"]
    user["device_id"] = device_id
    user["platform"] = "windows"
    return user


# ========================================================
# Splash
# ========================================================
def show_splash():
    base = assets_dir()

    splash = tk.Tk()
    splash.overrideredirect(True)
    splash.attributes("-topmost", True)

    try:
        ico = base / "icon.ico"
        if ico.exists():
            splash.iconbitmap(str(ico))
    except Exception:
        pass

    splash_img = base / "splash.png"

    if splash_img.exists():
        try:
            from PIL import Image, ImageTk
            img = Image.open(splash_img).convert("RGBA")

            max_w = 600
            if img.width > max_w:
                ratio = max_w / img.width
                new_w = max_w
                new_h = int(img.height * ratio)
                img = img.resize((new_w, new_h), Image.LANCZOS)
            else:
                new_w, new_h = img.size

            photo = ImageTk.PhotoImage(img)

            sw = splash.winfo_screenwidth()
            sh = splash.winfo_screenheight()
            x = (sw - new_w) // 2
            y = (sh - new_h) // 2
            splash.geometry(f"{new_w}x{new_h}+{x}+{y}")

            label = tk.Label(splash, image=photo,
                             borderwidth=0, highlightthickness=0,
                             bg="#0a1628")
            label.image = photo
            label.pack(fill="both", expand=True)

            splash.after(1800, splash.destroy)
            splash.mainloop()
            return
        except Exception as e:
            print(f"خطا در splash: {e}")

    w, h = 500, 380
    sw = splash.winfo_screenwidth()
    sh = splash.winfo_screenheight()
    x = (sw - w) // 2
    y = (sh - h) // 2
    splash.geometry(f"{w}x{h}+{x}+{y}")

    canvas = tk.Canvas(splash, width=w, height=h,
                       highlightthickness=0, bg="#7c3aed")
    canvas.pack(fill="both", expand=True)

    for i in range(h):
        r = int(124 + (6 - 124) * i / h)
        g = int(58 + (182 - 58) * i / h)
        b = int(237 + (212 - 237) * i / h)
        canvas.create_line(0, i, w, i, fill=f"#{r:02x}{g:02x}{b:02x}")

    canvas.create_text(w // 2, 105, text="⚡",
                       fill="white", font=("Segoe UI Emoji", 72))
    canvas.create_text(w // 2, 210, text="THE Eminence",
                       fill="white", font=("Inter", 26, "bold"))
    canvas.create_text(w // 2, 240,
                       text="Professional Electrical Calculator",
                       fill="#e0e7ff", font=("Inter", 10))

    splash.after(1800, splash.destroy)
    splash.mainloop()


# ========================================================
# Main
# ========================================================
def main():
    _apply_pending_update_on_start()
    _apply_pending_restore_on_start()

    try:
        from electrocalc.ui.ctk_ui import register_bundled_fonts
        register_bundled_fonts()
    except Exception as e:
        _log_error(type(e), e, e.__traceback__)

    try:
        show_splash()
    except Exception as e:
        _log_error(type(e), e, e.__traceback__)

    try:
        from electrocalc.data.database import init_db
        init_db()
    except Exception as e:
        _log_error(type(e), e, e.__traceback__)
        messagebox.showerror("خطا", f"دیتابیس:\n{e}")
        return

    try:
        from electrocalc.ui.login_window import LoginWindow
        from electrocalc.ui.main_window import MainWindow
    except Exception as e:
        _log_error(type(e), e, e.__traceback__)
        messagebox.showerror("خطا", f"بارگذاری:\n{e}")
        return

    # حالت بدون ورود: پرش مستقیم به پنجره اصلی با کاربر محلی
    if _open_mode_enabled():
        try:
            user = _open_mode_login()
        except Exception as e:
            _log_error(type(e), e, e.__traceback__)
            messagebox.showerror("خطا", f"ورود محلی:\n{e}")
            return
        try:
            app = MainWindow(current_user=user)
            app.run()
        except Exception as e:
            _log_error(type(e), e, e.__traceback__)
            messagebox.showerror("خطا", f"اجرا:\n{e}")
        return

    while True:
        try:
            login = LoginWindow()
            user = login.run()
        except Exception as e:
            _log_error(type(e), e, e.__traceback__)
            messagebox.showerror("خطا", f"Login:\n{e}")
            return

        if not user:
            return

        try:
            app = MainWindow(current_user=user)
            app.run()
        except Exception as e:
            _log_error(type(e), e, e.__traceback__)
            messagebox.showerror("خطا", f"اجرا:\n{e}")
            return

        # قفل خودکار: برگشت به صفحه ورود؛ بستن عادی: خروج
        if not getattr(app, "locked_out", False):
            return


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        _log_error(type(e), e, e.__traceback__)