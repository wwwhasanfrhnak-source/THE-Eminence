"""Login window using the shared THE Eminence enterprise design system."""

import os
import socket
import sqlite3
import time
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from PIL import Image, ImageSequence
import customtkinter as ctk

from electrocalc.auth import sessions
from electrocalc.config import themes as themes_module
from electrocalc.core import settings as settings_module
from electrocalc.core.zoom import DEFAULT_ZOOM
from electrocalc.data.database import get_connection
from electrocalc.ui.design_system import (
    configure_ttk, style_toplevel, TOKENS, pill_button,
    cancel_all_after, install_safe_after, window_frame, work_area,
)
from electrocalc.ui.zoom import photo_image
from electrocalc.ui.font_system import (
    FONT_EN, apply_tk_defaults, refresh_families, register_bundled_fonts,
)
from electrocalc.utils.avatar import get_avatar
from electrocalc.utils.paths import assets_dir

_MAX_ATTEMPTS = 5
_LOCK_SECONDS = 60
_ATTEMPT_WINDOW = 300
_failed_attempts = {}


def _import_only_mode():
    """حالت فقط-فایل‌حساب: حالت بیلد، فایل IMPORT_ONLY کنار برنامه یا متغیر محیطی."""
    try:
        from electrocalc.config import build_mode
        if getattr(build_mode, "IMPORT_ONLY", False):
            return True
    except Exception:
        pass
    try:
        from electrocalc.utils.paths import app_dir
        if (app_dir() / "IMPORT_ONLY").is_file():
            return True
    except Exception:
        pass
    return os.environ.get("ELECTROCALC_IMPORT_ONLY", "").strip().lower() \
        in ("1", "true", "yes")


def get_active_users():
    connection = get_connection()
    try:
        return list(connection.execute(
            """
            SELECT id, username, full_name, role, phone, active,
                   avatar_path, permissions, created_at
            FROM users
            WHERE active = 1
              AND (account_status IS NULL OR account_status = 'active')
              AND platform_windows = 1
            ORDER BY username
            """
        ).fetchall())
    finally:
        connection.close()


def has_any_users():
    connection = get_connection()
    try:
        return connection.execute(
            "SELECT 1 FROM users LIMIT 1"
        ).fetchone() is not None
    finally:
        connection.close()


def _throttle_remaining(username):
    now = time.monotonic()
    attempts = [t for t in _failed_attempts.get(username, [])
                if now - t < _ATTEMPT_WINDOW]
    _failed_attempts[username] = attempts
    if len(attempts) < _MAX_ATTEMPTS:
        return 0
    return max(0, int(_LOCK_SECONDS - (now - attempts[-1])))


def _record_failure(username):
    _failed_attempts.setdefault(username, []).append(time.monotonic())


def _clear_failures(username):
    _failed_attempts.pop(username, None)


class LoginWindow:
    def __init__(self):
        install_safe_after()
        ctk.set_widget_scaling(DEFAULT_ZOOM)
        self.theme_name = settings_module.get_setting("app_theme", "light")
        if self.theme_name not in themes_module.get_names():
            self.theme_name = "light"
        self.palette = themes_module.get_palette(self.theme_name)
        self.root = tk.Tk()
        self.root.title("ورود به THE Eminence")
        self.root.resizable(True, True)
        register_bundled_fonts()
        refresh_families(self.root)
        apply_tk_defaults(self.root)
        style_toplevel(self.root, self.palette)
        configure_ttk(ttk.Style(self.root), self.palette)
        self.user = None
        self.session_token = None
        self.session_id = None
        self.user_list = []
        self.first_run = not has_any_users()
        self.avatar_cache = {}
        self._anim_job = None
        self._anim_frames = []
        self._anim_on_done = None
        self._gif_cache = {}
        self._closed = False
        self._center()
        self._build_ui()

    def _center(self):
        self.root.update_idletasks()
        avail_w, avail_h = work_area(self.root)
        frame_w, frame_h = window_frame(self.root)
        width = max(360, min(520, avail_w - 24 - frame_w))
        height = max(400, min(750, avail_h - 24 - frame_h))
        self.root.minsize(min(480, width), min(640, height))
        x = max(0, (avail_w - width - frame_w) // 2)
        y = max(0, (avail_h - height - frame_h) // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def _build_ui(self):
        p = self.palette
        shell = tk.Frame(self.root, bg=p["bg"], padx=28, pady=15)
        shell.pack(fill="both", expand=True)

        # 1. لوگو
        brand_card = tk.Frame(shell, bg=p["sidebar"], highlightbackground=p["border"],
                              highlightthickness=1, padx=20, pady=15)
        brand_card.pack(fill="x", pady=(0, 10))
        tk.Label(brand_card, text="⚡  THE Eminence", bg=p["sidebar"], fg=p["accent"],
                 font=(FONT_EN, 24, "bold")).pack(anchor="center")
        tk.Label(brand_card, text="PROFESSIONAL ELECTRICAL MANAGEMENT",
                 bg=p["sidebar"], fg=p["muted"],
                 font=(FONT_EN, 9, "bold")).pack(pady=(4, 0))

        # ==================== دکمه Enter (بالای صفحه) ====================
        top_bar = tk.Frame(shell, bg=p["bg"])
        top_bar.pack(fill="x", pady=(5, 10))  # فاصله از لوگو و کادر پایین
        
        # عنوان سمت راست
        tk.Label(top_bar, text="به حساب کاربری خود وارد شوید", bg=p["bg"], fg=p["text"],
                 font=(TOKENS["font_family"], 15, "bold")).pack(side="right")
                 
        # دکمه عکس سمت چپ (با فاصله از پایین)
        self.enter_btn = tk.Label(top_bar, bg=p["bg"], cursor="hand2")
        self.enter_btn.pack(side="left", pady=5)
        self.enter_btn.bind("<Button-1>", lambda e: self._login())
        
        # بارگذاری تصویر دکمه‌ی ورود از پوشه‌ی assets
        png_path = assets_dir() / "enter_anim.png"
        try:
            img = Image.open(png_path)
            img = img.resize((45, 45), Image.LANCZOS)
            self._enter_img = photo_image(img)
            self.enter_btn.configure(image=self._enter_img)
        except Exception:
            self.enter_btn.configure(
                text="ورود ⏎",
                bg=p["accent"],
                fg="#FFFFFF",
                font=(TOKENS["font_family"], 10, "bold"),
                padx=16,
                pady=7,
            )
        # =========================================================================

        # 2. انتخاب سریع کاربر
        user_card = tk.Frame(shell, bg=p["sidebar"], highlightbackground=p["border"], highlightthickness=1)
        user_card.pack(fill="x", pady=(0, 10))
        tk.Label(user_card, text="انتخاب سریع کاربر", bg=p["sidebar"], fg=p["text"],
                 font=(TOKENS["font_family"], 10, "bold"), anchor="e").pack(fill="x", padx=14, pady=(8, 4))
        self.users_container = tk.Frame(user_card, bg=p["sidebar"])
        self.users_container.pack(fill="x", padx=10, pady=(0, 8))
        self._load_users()

        # 3. فرم ورود
        form = tk.Frame(shell, bg=p["sidebar"], highlightbackground=p["border"],
                        highlightthickness=1, padx=16, pady=10)
        form.pack(fill="x")
        self.username_var = tk.StringVar()
        self.password_var = tk.StringVar()
        tk.Label(form, text="نام کاربری", bg=p["sidebar"], fg=p["muted"],
                 font=(TOKENS["font_family"], 9, "bold"), anchor="e").pack(fill="x")
        ttk.Entry(form, textvariable=self.username_var).pack(fill="x", pady=(2, 8), ipady=4)
        tk.Label(form, text="رمز عبور", bg=p["sidebar"], fg=p["muted"],
                 font=(TOKENS["font_family"], 9, "bold"), anchor="e").pack(fill="x")
        self.pass_entry = ttk.Entry(form, textvariable=self.password_var, show="●")
        self.pass_entry.pack(fill="x", pady=(2, 4), ipady=4)

        # دکمه اتصال به شبکه برای کاربر جدید (همیشهvisible)
        import_link = tk.Label(
            form, text="📥 ورود با فایل حساب",
            bg=p["sidebar"], fg=p["muted"], cursor="hand2",
            font=(TOKENS["font_family"], 8), anchor="e",
        )
        import_link.pack(fill="x", pady=(2, 0))
        import_link.bind("<Button-1>", lambda _e: self._import_account_file())

        # شناسه دستگاه — برای صدور فایل حساب ECACC به مدیر ارسال می‌شود
        try:
            from electrocalc.core import device_identity
            device_id = device_identity.get_device_id()
        except Exception:
            device_id = "—"
        dev_row = tk.Frame(form, bg=p["sidebar"])
        dev_row.pack(fill="x", pady=(6, 0))
        tk.Label(dev_row, text="شناسه دستگاه", bg=p["sidebar"],
                 fg=p["muted"],
                 font=(TOKENS["font_family"], 8, "bold"),
                 anchor="e").pack(side="right", padx=(0, 6))
        self._device_id_var = tk.StringVar(value=device_id)
        dev_entry = ttk.Entry(dev_row, textvariable=self._device_id_var,
                              state="readonly", font=(TOKENS["font_family"], 8))
        dev_entry.pack(side="right", fill="x", expand=True, ipady=2)
        copy_link = tk.Label(dev_row, text="📋 کپی", bg=p["sidebar"],
                             fg=p["accent"], cursor="hand2",
                             font=(TOKENS["font_family"], 8))
        copy_link.pack(side="left", padx=(6, 0))
        copy_link.bind("<Button-1>", lambda _e: self._copy_device_id())
        tk.Label(form, text="برای دریافت فایل حساب، این شناسه را به مدیر "
                            "بدهید.", bg=p["sidebar"], fg=p["muted"],
                 font=(TOKENS["font_family"], 7), anchor="e",
                 wraplength=280, justify="right").pack(fill="x")

        # 4. فضای انیمیشن (تیک و ضربدر) - با فاصله بیشتر از فرم
        self.anim_frame = tk.Frame(shell, bg=p["bg"], height=90)
        self.anim_frame.pack(fill="x", pady=(15, 0))  # فاصله ۱۵ پیکسلی از بالا
        self.anim_frame.pack_propagate(False)
        self.anim_label = tk.Label(self.anim_frame, bg=p["bg"])
        self.anim_label.pack(expand=True)

        tk.Label(shell, text="THE Eminence  •  محیط امن مدیریت پروژه‌های برق",
                 bg=p["bg"], fg=p["muted"], font=(TOKENS["font_family"], 8)).pack(side="bottom", pady=(5, 0))

        # 5. فعال کردن Enter کیبورد
        self.root.bind("<Return>", lambda event: self._login())
        self.pass_entry.bind("<Return>", lambda event: self._login())
        self.root.protocol("WM_DELETE_WINDOW", self._cancel)

        if self.user_list:
            self._pick_user(0)

    def _load_users(self):
        for child in self.users_container.winfo_children():
            child.destroy()
        self.user_list = get_active_users()
        self.avatar_cache.clear()
        if not self.user_list:
            tk.Label(self.users_container, text="هیچ کاربر فعالی وجود ندارد",
                     font=(TOKENS["font_family"], 9), bg=self.palette["sidebar"],
                     fg=self.palette["danger"], pady=10).pack(fill="x")
            if self.first_run:
                if _import_only_mode():
                    tk.Label(
                        self.users_container,
                        text=(
                            "برای شروع، فایل حسابی که مدیر برایتان فرستاده "
                            "را وارد کنید.\nاز لینک «ورود با فایل حساب» "
                            "زیر فرم استفاده کنید."
                        ),
                        font=(TOKENS["font_family"], 9),
                        bg=self.palette["sidebar"],
                        fg=self.palette["muted"], pady=12,
                        justify="center",
                    ).pack(fill="x")
                else:
                    pill_button(
                        self.users_container,
                        "ایجاد مدیر اولیه",
                        command=self._create_first_admin,
                    ).pack(fill="x", padx=8, pady=(0, 8))
            return
        for index, user in enumerate(self.user_list):
            self.avatar_cache[f"av_{index}"] = get_avatar(user, 34)
            row = tk.Frame(self.users_container, bg=self.palette["sidebar"], cursor="hand2",
                           highlightbackground=self.palette["border"], highlightthickness=1)
            row.pack(fill="x", pady=3)
            avatar = self.avatar_cache[f"av_{index}"]
            if avatar:
                image_label = tk.Label(row, image=avatar, bg=self.palette["sidebar"])
                image_label.image = avatar
                image_label.pack(side="right", padx=8, pady=5)
            display_name = user["full_name"] or user["username"]
            name_label = tk.Label(row, text=display_name, font=(TOKENS["font_family"], 9, "bold"),
                                  bg=self.palette["sidebar"], fg=self.palette["text"], anchor="e", padx=10, pady=9)
            name_label.pack(side="right", fill="x", expand=True)
            for widget in (row, name_label):
                widget.bind("<Button-1>", lambda event, idx=index: self._pick_user(idx))
                widget.bind("<Enter>", lambda event, target=row: target.configure(bg=self.palette["bg"]))
                widget.bind("<Leave>", lambda event, target=row: target.configure(bg=self.palette["sidebar"]))

    def _copy_device_id(self):
        value = self._device_id_var.get()
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(value)
            self.root.update()
        except Exception:
            pass

    def _import_account_file(self):
        from tkinter import filedialog, simpledialog
        path = filedialog.askopenfilename(
            parent=self.root,
            title="انتخاب فایل حساب",
            filetypes=[("فایل حساب ElectroCalc", "*.ecacc"),
                       ("همه فایل‌ها", "*.*")],
        )
        if not path:
            return
        passphrase = simpledialog.askstring(
            "گذرواژه فایل",
            "گذرواژه‌ای که مدیر برای فایل حساب تعیین کرده را وارد کنید:",
            show="*", parent=self.root)
        if not passphrase:
            return
        try:
            from electrocalc.core import account_transfer
            username = account_transfer.import_account(path, passphrase)
        except Exception as exc:
            messagebox.showerror("ورود فایل حساب", str(exc), parent=self.root)
            return
        self._load_users()
        for i, u in enumerate(self.user_list):
            if u["username"] == username:
                self._pick_user(i)
                break
        messagebox.showinfo(
            "ورود فایل حساب",
            f"حساب «{username}» با موفقیت وارد شد.\n"
            "اکنون با رمز عبور خود وارد شوید.",
            parent=self.root)

    def _create_first_admin(self):
        username = simpledialog.askstring(
            "ایجاد مدیر اولیه",
            "نام کاربری مدیر را وارد کنید:",
            parent=self.root,
        )
        if username is None:
            return
        password = simpledialog.askstring(
            "ایجاد مدیر اولیه",
            "رمز عبور (حداقل ۸ نویسه):",
            show="*",
            parent=self.root,
        )
        if password is None:
            return
        confirmation = simpledialog.askstring(
            "تأیید رمز عبور",
            "رمز عبور را دوباره وارد کنید:",
            show="*",
            parent=self.root,
        )
        if confirmation is None:
            return
        if password != confirmation:
            messagebox.showerror(
                "ایجاد مدیر اولیه",
                "رمزهای عبور یکسان نیستند.",
                parent=self.root,
            )
            return

        try:
            from electrocalc.auth.users import create_first_admin
            create_first_admin(username, password)
        except (ValueError, PermissionError, sqlite3.Error) as exc:
            messagebox.showerror(
                "ایجاد مدیر اولیه", str(exc), parent=self.root
            )
            return

        self.first_run = False
        self._load_users()
        self.username_var.set(username.strip())
        self.password_var.set("")
        messagebox.showinfo(
            "ایجاد مدیر اولیه",
            "حساب مدیر ساخته شد. اکنون با رمز انتخاب‌شده وارد شوید.",
            parent=self.root,
        )

    def _pick_user(self, idx):
        if 0 <= idx < len(self.user_list):
            self.username_var.set(self.user_list[idx]["username"])
            self.password_var.set("")
            self.pass_entry.focus_set()

    def _stop_anim(self):
        """توقف انیمیشن جاری و پاک کردن فریم‌ها و زمان‌بندی قبلی."""
        if self._anim_job is not None:
            try:
                self.anim_frame.after_cancel(self._anim_job)
            except (tk.TclError, AttributeError):
                pass
            self._anim_job = None
        self._anim_frames = []
        self._anim_on_done = None
        try:
            if self.anim_label.winfo_exists():
                self.anim_label.configure(image="")
        except (tk.TclError, AttributeError):
            pass

    def _load_gif_frames(self, gif_name, size=(70, 70)):
        """فریم‌های GIF را یک‌بار می‌خواند و برای دفعات بعد کش می‌کند."""
        cached = self._gif_cache.get(gif_name)
        if cached is not None:
            return cached

        frames = []
        try:
            with Image.open(assets_dir() / gif_name) as img:
                default_duration = int(img.info.get("duration") or 60)
                for frame in ImageSequence.Iterator(img):
                    duration = frame.info.get("duration") or default_duration
                    photo = photo_image(
                        frame.convert("RGBA").resize(size, Image.LANCZOS)
                    )
                    frames.append((photo, max(10, int(duration))))
        except Exception:
            frames = []

        self._gif_cache[gif_name] = frames
        return frames

    def _show_anim(self, gif_name, on_done=None):
        """پخش یک‌باره‌ی GIF با تأخیر واقعی هر فریم؛ فریم آخر ثابت می‌ماند."""
        self._stop_anim()
        if self._closed:
            return

        frames = self._load_gif_frames(gif_name)
        if not frames:
            self._anim_on_done = on_done
            try:
                self._anim_job = self.anim_frame.after(0, self._finish_anim)
            except tk.TclError:
                self._anim_job = None
            return

        self._anim_frames = frames
        self._anim_on_done = on_done
        state = {"index": 0}

        def schedule(delay, callback):
            try:
                self._anim_job = self.anim_frame.after(delay, callback)
            except tk.TclError:
                self._anim_job = None

        def step():
            self._anim_job = None
            if self._closed:
                return
            index = state["index"]
            if index >= len(frames):
                return
            photo, duration = frames[index]
            try:
                if not self.anim_frame.winfo_exists():
                    return
                self.anim_label.configure(image=photo)
            except tk.TclError:
                return
            state["index"] = index + 1
            if state["index"] < len(frames):
                schedule(duration, step)
            else:
                schedule(duration, self._finish_anim)

        step()

    def _finish_anim(self):
        """اجرای callback پایان انیمیشن — فقط اگر پنجره هنوز زنده باشد."""
        self._anim_job = None
        if self._closed:
            return
        callback, self._anim_on_done = self._anim_on_done, None
        if callback:
            try:
                callback()
            except tk.TclError:
                pass

    def _login(self):
        username = self.username_var.get().strip()
        password = self.password_var.get()
        
        if not username or not password:
            messagebox.showwarning("ورود", "نام کاربری و رمز عبور را وارد کنید.", parent=self.root)
            return

        remaining = _throttle_remaining(username)
        if remaining:
            messagebox.showwarning(
                "ورود موقتاً قفل است",
                f"تلاش‌های ناموفق زیاد بوده است. {remaining} ثانیه صبر کنید.",
                parent=self.root,
            )
            return

        try:
            device_id = sessions.get_device_identity()
        except Exception:
            device_id = ""
        try:
            device_name = socket.gethostname()
        except Exception:
            device_name = "Windows"

        try:
            result = sessions.start_login(
                username, password,
                platform="windows",
                device_id=device_id,
                device_name=device_name,
                ip_address="127.0.0.1",
            )
        except sessions.SessionError as exc:
            _record_failure(username)
            self._show_anim("error.gif")
            messagebox.showerror("ورود ناموفق", str(exc), parent=self.root)
            self.password_var.set("")
            self.pass_entry.focus_set()
            return

        _clear_failures(username)
        authenticated_user = dict(result["user"])
        authenticated_user["session_token"] = result["token"]
        authenticated_user["session_id"] = result["session_id"]
        authenticated_user["device_id"] = device_id
        authenticated_user["platform"] = "windows"
        self.user = authenticated_user
        self.session_token = result["token"]
        self.session_id = result["session_id"]
        self._show_anim("success.gif", on_done=self._login_success)

    def _login_success(self):
        """بعد از پایان انیمیشن موفقیت، پنجره به‌آرامی بسته می‌شود."""
        self._closed = True
        try:
            self.root.after(400, self._destroy_window)
        except tk.TclError:
            pass

    def _destroy_window(self):
        self._shutdown()

    def _shutdown(self):
        self._closed = True
        self._stop_anim()
        try:
            cancel_all_after(self.root)
        except Exception:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _cancel(self):
        self.user = None
        self._shutdown()

    def run(self):
        try:
            self.root.mainloop()
        finally:
            self._closed = True
            self._stop_anim()
            try:
                cancel_all_after(self.root)
            except Exception:
                pass
        return self.user