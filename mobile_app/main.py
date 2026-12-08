import sys
import threading
from contextlib import closing
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
PARENT_DIR = APP_DIR.parent
# Desktop checkout: mobile_app/../electrocalc.  Android/Buildozer staging:
# the shared package is copied next to main.py (stage/electrocalc).
ELECTRO_DIR = APP_DIR / "electrocalc"
if not ELECTRO_DIR.is_dir():
    ELECTRO_DIR = PARENT_DIR / "electrocalc"

if str(ELECTRO_DIR) not in sys.path:
    sys.path.insert(0, str(ELECTRO_DIR))
if str(PARENT_DIR) not in sys.path:
    sys.path.insert(0, str(PARENT_DIR))
if str(APP_DIR) in sys.path:
    sys.path.remove(str(APP_DIR))
sys.path.insert(0, str(APP_DIR))

from kivy.clock import Clock
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.logger import Logger
from kivy.resources import resource_add_path
from kivymd.app import MDApp
from kivymd.uix.screenmanager import MDScreenManager

import api
import permissions as perm_module
from auth import (
    authenticate_local,
    bootstrap_local_admin,
    cache_online_profile,
    cache_online_session,
    local_user_count,
    password_change_required,
    set_local_password,
)
from database import get_connection, initialize_database
from core.settings import DARK_THEMES, THEMES, get_all_settings
from core.settings import get_setting, set_setting
from core.zoom import ZoomViewport, clamp_zoom
from electrocalc.core.zoom import DEFAULT_ZOOM, zoom_setting_key
from rtl import rtl
from views.dashboard_screen import DashboardScreen
from views.login_screen import LoginScreen

Logger.info("ElectroCalc: module_import")


APP_DIR = Path(__file__).resolve().parent
ASSET_DIR = APP_DIR / "assets"
FONT_PATH = ASSET_DIR / "Vazirmatn-Regular.ttf"

COLORS = {
    "bg": (0.957, 0.969, 0.988, 1),
    "card": (1.0, 1.0, 1.0, 1),
    "accent": (0.220, 0.404, 0.910, 1),
    "accent_soft": (0.898, 0.925, 0.996, 1),
    "text": (0.122, 0.161, 0.216, 1),
    "muted": (0.420, 0.455, 0.529, 1),
    "border": (0.878, 0.906, 0.957, 1),
    "success": (0.086, 0.639, 0.404, 1),
    "danger": (0.859, 0.196, 0.251, 1),
    "warning": (0.851, 0.467, 0.024, 1),
}


class ElectroCalcApp(MDApp):
    def on_start(self):
        Logger.info("ElectroCalc: app_start")

    def build(self):
        Logger.info("ElectroCalc: build_begin")
        self.title = "ElectroCalc"
        self.theme_cls.theme_style = "Light"
        self.theme_cls.primary_palette = "Blue"
        self.theme_cls.accent_palette = "Indigo"
        self.colors = dict(COLORS)

        self.current_user = None
        self.current_permissions = set()
        self.current_server = ""
        self.current_token = ""
        self.online = False
        self.zoom_scale = DEFAULT_ZOOM
        try:
            Window.softinput_mode = "below_target"
        except Exception:
            pass

        resource_add_path(str(ASSET_DIR))
        if FONT_PATH.is_file():
            LabelBase.register(name="Vazirmatn", fn_regular=str(FONT_PATH))
            # KivyMD rewrites font_name from its theme font styles, which all
            # point at the Roboto families, so point those at Vazirmatn too.
            for family in (
                "Roboto",
                "RobotoThin",
                "RobotoLight",
                "RobotoMedium",
                "RobotoBlack",
            ):
                LabelBase.register(
                    name=family,
                    fn_regular=str(FONT_PATH),
                    fn_bold=str(FONT_PATH),
                    fn_italic=str(FONT_PATH),
                    fn_bolditalic=str(FONT_PATH),
                )

        initialize_database()
        with closing(get_connection()) as connection:
            theme_key = get_all_settings(connection).get("app_theme", "light")
        theme = THEMES.get(theme_key, THEMES["light"])
        self.colors.update(theme)
        self.theme_key = theme_key if theme_key in THEMES else "light"
        self.theme_cls.theme_style = (
            "Dark" if self.theme_key in DARK_THEMES else "Light"
        )

        manager = MDScreenManager()
        manager.add_widget(LoginScreen(name="login"))
        manager.add_widget(DashboardScreen(name="dashboard"))
        self.screen_manager = manager
        self.zoom_viewport = ZoomViewport(
            manager,
            on_zoom=self.set_zoom,
            background_color=self.colors.get("bg"),
        )
        return self.zoom_viewport

    def apply_theme(self, theme_key: str) -> None:
        if theme_key not in THEMES:
            raise ValueError("پوسته انتخاب‌شده معتبر نیست.")

        old_colors = self.colors
        new_colors = dict(COLORS)
        new_colors.update(THEMES[theme_key])
        replacements = {
            tuple(old_colors[key]): tuple(new_colors[key])
            for key in ("bg", "card", "accent", "accent_soft", "text", "muted", "border", "success", "danger", "warning")
            if key in old_colors and key in new_colors
        }
        self.colors = new_colors
        self.theme_key = theme_key
        self.theme_cls.theme_style = (
            "Dark" if theme_key in DARK_THEMES else "Light"
        )

        if self.root is None:
            return
        self.zoom_viewport.set_background_color(new_colors["bg"])
        color_properties = (
            "md_bg_color",
            "text_color",
            "specific_text_color",
            "line_color",
            "line_color_focus",
            "indicator_color",
            "background_color",
            "panel_color",
            "selected_color_background",
        )
        for widget in self.root.walk():
            if hasattr(widget, "colors"):
                widget.colors = dict(new_colors)
            for property_name in color_properties:
                if not hasattr(widget, property_name):
                    continue
                value = getattr(widget, property_name)
                if isinstance(value, (tuple, list)) and len(value) == 4:
                    replacement = replacements.get(tuple(value))
                    if replacement is not None:
                        setattr(widget, property_name, replacement)

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------
    def authenticate(self, username: str, password: str, server: str = ""):
        """ورود آنلاین (سرور LAN) یا آفلاین (حساب کش‌شده)."""
        return self._apply_auth(self._auth_result(username, password, server))

    def authenticate_async(self, username, password, server, callback):
        """Run the network login off the UI thread, then resume on it."""

        def worker():
            try:
                result = self._auth_result(username, password, server)
            except Exception:
                result = {
                    "ok": False,
                    "message": "خطای غیرمنتظره در ورود؛ دوباره تلاش کنید.",
                }
            Clock.schedule_once(
                lambda _dt: self._finish_async(result, callback), 0
            )

        threading.Thread(
            target=worker, name="mobile-login", daemon=True
        ).start()

    def _finish_async(self, result, callback):
        if result.get("ok") and result.get("must_change"):
            self._pending_login = result
            Logger.info(
                "ElectroCalc: password_change_required user=%s"
                % (result.get("user") or {}).get("username", "")
            )
            if callback:
                callback(True, "", True)
            return
        ok, message = self._apply_auth(result)
        if callback:
            callback(ok, message, False)

    def _auth_result(self, username, password, server=""):
        server = (server or "").strip()
        if server:
            try:
                data = api.login(server, username, password)
            except api.ApiError as exc:
                return {"ok": False, "message": str(exc)}
            user = dict(data.get("user") or {})
            if not user.get("username"):
                return {"ok": False, "message": "پاسخ سرور معتبر نیست."}
            permissions = list(data.get("permissions") or [])
            try:
                cache_online_session(user, password, permissions)
            except Exception:
                pass
            return {
                "ok": True,
                "user": user,
                "permissions": permissions,
                "server": api.normalize_server(server),
                "token": data.get("token", ""),
                "online": True,
            }

        if local_user_count() == 0:
            user, effective, error = bootstrap_local_admin(username, password)
            if user is None:
                return {
                    "ok": False,
                    "message": error or "ایجاد مدیر اولیه ناموفق بود.",
                }
            return {
                "ok": True,
                "user": dict(user),
                "permissions": sorted(effective),
                "server": "",
                "token": "",
                "online": False,
                "must_change": True,
            }

        user, effective, error = authenticate_local(username, password)
        if user is None:
            Logger.info("ElectroCalc: login=denied user=%s" % username)
            return {
                "ok": False,
                "message": error or "نام کاربری یا رمز عبور نادرست است.",
            }
        Logger.info("ElectroCalc: login=ok user=%s" % username)
        return {
            "ok": True,
            "user": dict(user),
            "permissions": sorted(effective),
            "server": "",
            "token": "",
            "online": False,
            "must_change": password_change_required(user["username"]),
        }

    def _apply_auth(self, result):
        if not result.get("ok"):
            return False, result.get("message", "")
        if result.get("must_change"):
            self._pending_login = result
            return True, ""
        self._enter_dashboard(
            result["user"],
            result["permissions"],
            server=result["server"],
            token=result["token"],
            online=result["online"],
        )
        return True, ""

    def complete_forced_change(self, new_password):
        """Apply the mandatory first-login password change and open the app."""
        pending = getattr(self, "_pending_login", None)
        if not pending:
            return False, "درخواست تغییر رمز معتبر نیست."
        username = (pending.get("user") or {}).get("username", "")
        ok, message = set_local_password(username, new_password)
        if not ok:
            return False, message
        self._pending_login = None
        self._enter_dashboard(
            pending["user"],
            pending["permissions"],
            server=pending.get("server", ""),
            token=pending.get("token", ""),
            online=pending.get("online", False),
        )
        Logger.info("ElectroCalc: password_changed user=%s" % username)
        return True, ""

    def cancel_forced_change(self):
        self._pending_login = None

    def restore_session(self):
        """بازیابی نشست ذخیره‌شده و اعتبارسنجی دوباره با سرور."""
        session = api.load_session()
        if not session:
            return False
        server = session.get("server", "")
        token = session.get("token", "")
        try:
            data = api.me(server, token)
        except api.ApiError:
            api.clear_session()
            return False
        user = dict(data.get("user") or {})
        if not user.get("username"):
            api.clear_session()
            return False
        permissions = list(data.get("permissions") or [])
        try:
            cache_online_profile(user, permissions)
        except Exception:
            pass
        self._enter_dashboard(
            user,
            permissions,
            server=server,
            token=token,
            online=True,
        )
        return True

    def restore_session_async(self):
        """اعتبارسنجی نشست در نخ کارگر تا رابط کاربری قفل نشود."""
        if getattr(self, "_restoring", False) or self.current_user:
            return
        session = api.load_session()
        if not session:
            return
        self._restoring = True
        server = session.get("server", "")
        token = session.get("token", "")

        def worker():
            data = None
            try:
                data = api.me(server, token)
            except api.ApiError:
                api.clear_session()
            Clock.schedule_once(
                lambda _dt: self._apply_restore(session, data), 0
            )

        threading.Thread(
            target=worker, name="session-restore", daemon=True
        ).start()

    def _apply_restore(self, session, data):
        self._restoring = False
        if not data or not isinstance(data.get("user"), dict):
            return
        user = data["user"]
        if not user.get("username"):
            return
        permissions = list(data.get("permissions") or [])
        try:
            cache_online_profile(user, permissions)
        except Exception:
            pass
        self._enter_dashboard(
            user,
            permissions,
            server=session.get("server", ""),
            token=session.get("token", ""),
            online=True,
        )

    def on_pause(self):
        return True

    def on_resume(self):
        """Revalidate the session so revoked grants do not linger."""
        if not (self.online and self.current_server and self.current_token):
            return
        server = self.current_server
        token = self.current_token

        def worker():
            try:
                data = api.me(server, token)
            except api.ApiError:
                Clock.schedule_once(lambda _dt: self._session_expired(), 0)
                return
            Clock.schedule_once(lambda _dt: self._apply_profile(data), 0)

        threading.Thread(
            target=worker, name="session-refresh", daemon=True
        ).start()

    def _apply_profile(self, data):
        user = dict((data or {}).get("user") or {})
        if not user.get("username") or not self.current_token:
            return
        permissions = list(data.get("permissions") or [])
        self.current_user = user
        self.current_permissions = set(permissions)
        try:
            cache_online_profile(user, permissions)
        except Exception:
            pass
        dashboard = self.screen_manager.get_screen("dashboard")
        dashboard.set_user(user, self.current_permissions)
        dashboard.refresh_panels()

    def _session_expired(self):
        self.current_user = None
        self.current_permissions = set()
        self.current_server = ""
        self.current_token = ""
        self.online = False
        api.clear_session()
        self.set_zoom(DEFAULT_ZOOM, persist=False)
        self.screen_manager.current = "login"
        login = self.screen_manager.get_screen("login")
        login.message.text = rtl("نشست شما منقضی شده است؛ دوباره وارد شوید.")

    def _enter_dashboard(self, user, permissions, server="", token="",
                         online=False):
        self.current_user = user
        self.current_permissions = set(permissions or [])
        self.current_server = server
        self.current_token = token
        self.online = online
        username = user.get("username", "")
        zoom_value = DEFAULT_ZOOM
        if username:
            with closing(get_connection()) as connection:
                zoom_value = get_setting(
                    connection,
                    zoom_setting_key(username),
                    str(DEFAULT_ZOOM),
                )
        self.set_zoom(zoom_value, persist=False)
        dashboard = self.screen_manager.get_screen("dashboard")
        dashboard.set_user(user, self.current_permissions)
        self.screen_manager.current = "dashboard"
        Logger.info(
            "ElectroCalc: screen=dashboard user=%s superadmin=%s online=%s"
            % (
                user.get("username", ""),
                int(bool(user.get("is_superadmin"))),
                int(bool(online)),
            )
        )

    def logout(self) -> None:
        if self.online and self.current_server and self.current_token:
            api.logout(self.current_server, self.current_token)
        self.set_zoom(DEFAULT_ZOOM, persist=False)
        self.current_user = None
        self.current_permissions = set()
        self.current_server = ""
        self.current_token = ""
        self.online = False
        login = self.screen_manager.get_screen("login")
        login.password_field.text = ""
        login.message.text = ""
        self.screen_manager.current = "login"
        Logger.info("ElectroCalc: screen=login action=logout")

    def set_zoom(self, value, persist=True):
        self.zoom_scale = clamp_zoom(value)
        viewport = getattr(self, "zoom_viewport", None)
        if viewport is not None:
            viewport.set_zoom(self.zoom_scale)
        username = (self.current_user or {}).get("username", "")
        if persist and username:
            with closing(get_connection()) as connection:
                set_setting(
                    connection,
                    zoom_setting_key(username),
                    str(self.zoom_scale),
                )
        manager = getattr(self, "screen_manager", None)
        if manager is not None:
            dashboard = manager.get_screen("dashboard")
            dashboard.update_zoom_display()
            dashboard.system_panel.update_zoom_display()
        for widget in tuple(Window.children):
            update_zoom = getattr(widget, "set_zoom_scale", None)
            if callable(update_zoom):
                update_zoom(self.zoom_scale)
        return self.zoom_scale

    def adjust_zoom(self, amount):
        return self.set_zoom(self.zoom_scale + amount)

    def reset_zoom(self):
        return self.set_zoom(DEFAULT_ZOOM)

    # ------------------------------------------------------------------
    # Data access
    # ------------------------------------------------------------------
    def summary_counts(self):
        from database import dashboard_counts

        return dashboard_counts(self.current_permissions)

    def remote_summary_counts(self):
        if not (self.online and self.current_token):
            return self.summary_counts()
        data = api.summary(self.current_server, self.current_token)
        return data.get("counts") or {}

    def has_permission(self, permission):
        if self.current_user is None:
            return False
        if perm_module.is_superadmin(self.current_user):
            return True
        key = perm_module.LEGACY_ALIASES.get(permission, permission)
        effective = self.current_permissions
        if key in effective:
            return True
        if key.endswith(".export") and "exports.data" in effective:
            return True
        return f"{key.split('.', 1)[0]}.manage" in effective


if __name__ == "__main__":
    ElectroCalcApp().run()
