"""Authenticated request context for permission checks in the domain layer."""

from contextvars import ContextVar, copy_context
from dataclasses import dataclass
from functools import wraps
from time import monotonic

from electrocalc.auth import permissions


@dataclass(frozen=True)
class _AuthenticatedPrincipal:
    token: str
    platform: str


_current_actor = ContextVar("electrocalc_actor", default=None)
_recent_reauthentication = ContextVar("electrocalc_reauthentication", default=None)


def _resolve_principal(principal):
    from electrocalc.auth.sessions import SessionError, validate_token

    # اعتبارسنجی نشست در هر فراخوانی الزامی است: غیرفعال‌سازی حساب،
    # لغو نشست یا مسدودی دستگاه باید بلافاصله اعمال شود و cache مجاز نیست.
    try:
        session = validate_token(
            principal.token, platform=principal.platform, touch=False
        )
    except SessionError as exc:
        _current_actor.set(None)
        raise PermissionError("نشست معتبر نیست؛ دوباره وارد شوید.") from exc

    user = dict(session["user"])
    user["session_token"] = principal.token
    user["session_id"] = session["session_id"]
    user["platform"] = session["platform"]
    user["device_id"] = session["device_id"]
    return user


def set_actor(user):
    """Set context only from a live session returned by the auth flow."""
    _current_actor.set(None)
    if user is None:
        return None

    data = dict(user)
    token = data.get("session_token")
    platform = str(data.get("platform") or "").strip().lower()
    if not isinstance(token, str) or not token or platform not in ("windows",):
        raise PermissionError("هویت کاربر باید از نشست احراز‌شده دریافت شود.")

    principal = _AuthenticatedPrincipal(token=token, platform=platform)
    authenticated = _resolve_principal(principal)
    if data.get("username") != authenticated.get("username"):
        raise PermissionError("هویت کاربر با نشست معتبر مطابقت ندارد.")
    _current_actor.set(principal)
    return authenticated


def clear_actor():
    _current_actor.set(None)


def mark_reauthenticated(username):
    _recent_reauthentication.set((str(username), monotonic()))


def consume_reauthentication(username, max_age_seconds=60):
    proof = _recent_reauthentication.get()
    _recent_reauthentication.set(None)
    if not proof or proof[0] != str(username):
        return False
    return monotonic() - proof[1] <= max_age_seconds


def clear_reauthentication():
    _recent_reauthentication.set(None)


def current_actor():
    principal = _current_actor.get()
    if principal is None:
        return None
    if not isinstance(principal, _AuthenticatedPrincipal):
        _current_actor.set(None)
        raise PermissionError("زمینه احراز هویت معتبر نیست.")
    return _resolve_principal(principal)


def run_in_context(function):
    """Run a callable immediately in a copy of the current context."""
    return copy_context().run(function)


def bind_context(function):
    """Capture the current context and return a callable safe for a worker thread."""
    context = copy_context()

    @wraps(function)
    def run(*args, **kwargs):
        return context.run(function, *args, **kwargs)

    return run


def audit(action, object_type="", object_id=None, description="",
          old_value="", new_value="", status=""):
    """Record an event and allow persistence errors to reach the caller."""
    from electrocalc.core import audit as audit_module

    actor = current_actor()
    audit_module.log_action(
        actor["username"] if actor else "system", action, object_type,
        object_id, description, old_value=old_value, new_value=new_value,
        status=status,
    )


def has(permission):
    actor = current_actor()
    return bool(actor and permissions.has_permission(actor, permission))


def require(permission):
    actor = require_actor()
    if not permissions.has_permission(actor, permission):
        raise PermissionError(
            "مجوز لازم برای این عملیات را ندارید."
        )
    return True


def require_any(permission_list):
    actor = require_actor()
    if not permissions.has_any_permission(actor, permission_list):
        raise PermissionError("مجوز لازم برای این عملیات را ندارید.")
    return True


def require_actor(actor=None):
    """Return the authenticated principal, optionally matching a supplied actor."""
    authenticated = current_actor()
    if authenticated is None:
        raise PermissionError("برای انجام این عملیات باید وارد شوید.")
    if actor is not None:
        try:
            username = actor["username"]
        except (KeyError, IndexError, TypeError):
            raise PermissionError("هویت کاربر معتبر نیست.") from None
        if username != authenticated["username"]:
            raise PermissionError("هویت کاربر با نشست جاری مطابقت ندارد.")
    return authenticated


def actor_username():
    actor = current_actor()
    return actor["username"] if actor else ""
