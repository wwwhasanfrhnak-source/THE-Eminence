"""سیستم مجوزهای پویا، اختصاصی و سازگار با داده‌های قدیمی.

قواعد اصلی:
- مجوزهای واقعی در جدول ``user_permissions`` ذخیره می‌شوند؛ نقش تنها
  برچسب نمایشی/مهاجرت است و دسترسی جدیدی ایجاد نمی‌کند.
- مدیر اصلی (is_superadmin) همیشه همه مجوزها را دارد.
- مجوزهای قدیمی مثل ``create_project`` به کلیدهای جدید نگاشت می‌شوند.
- مجوزهای گروهی/مدیریتی قابل توسعه‌اند و در جدول ``permissions`` قرار دارند.
"""

from __future__ import annotations

import re
import time
from datetime import datetime

from electrocalc.auth import catalog
from electrocalc.data.database import get_connection

# سازگاری با کدهای قبلی
PERMISSIONS = dict(catalog.PERMISSION_LABELS)
DEFAULTS = {key: list(value) for key, value in catalog.ROLE_MIGRATION_DEFAULTS.items()}
TAB_PERMISSIONS = catalog.TAB_PERMISSIONS

_CACHE_TTL_SECONDS = 2.0
_permission_cache = {}
_KEY_RE = re.compile(r"^[a-z][a-z0-9_.-]{1,80}$")


def _now():
    return datetime.now().isoformat()


def _invalidate_cache(username=None):
    if username is None:
        _permission_cache.clear()
        return
    for key in list(_permission_cache):
        if key[0] == username:
            _permission_cache.pop(key, None)


def _row_value(user, name, default=None):
    if user is None:
        return default
    try:
        return user[name]
    except (KeyError, IndexError, TypeError):
        return default


def is_superadmin(user):
    """مدیر اصلی؛ تنها این حساب از محدودیت مجوزها مستثنی است."""
    if not user:
        return False
    value = _row_value(user, "is_superadmin")
    if value is None:
        return False
    return bool(int(value or 0))


def _section_permissions(section):
    prefix = f"{section}."
    return {
        key for key in catalog.ALL_PERMISSIONS
        if key.startswith(prefix)
    }


def expand_permissions(keys):
    """مجوزهای قدیمی/کوتاه را به مجموعه کامل کلیدهای جدید تبدیل می‌کند."""
    result = set()
    for raw in keys:
        key = str(raw or "").strip()
        if not key:
            continue
        mapped = catalog.LEGACY_ALIASES.get(key, key)
        result.add(mapped)
        if key in catalog.PERMISSION_KEYS:
            result.add(key)
        # «manage» فقط همان سطح را گسترش می‌دهد؛ مثلاً
        # payroll.employees.manage نباید مجوز تأیید/پرداخت کل Payroll را بدهد.
        section = mapped.rsplit(".", 1)[0]
        if mapped.endswith(".manage"):
            result.update(_section_permissions(section))
        # مجوز خروجی سراسری، همه خروجی‌های بخشی را هم پوشش می‌دهد.
        if mapped == "exports.data":
            result.update(
                perm for perm in catalog.ALL_PERMISSIONS
                if perm.endswith(".export")
            )
        # مدیرت تنظیمات، تنظیمات شخصی را هم شامل می‌شود.
        if mapped == "settings.manage":
            result.add("settings.personal")
        if mapped == "profile.edit":
            result.add("profile.view")
    return result


def _split_legacy(value):
    if not value:
        return []
    return [part.strip() for part in str(value).split(",") if part.strip()]


def _load_explicit_permissions(username):
    """Load authoritative permission rows; migration owns legacy conversion."""
    found = set()
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT permission_key FROM user_permissions "
            "WHERE username = ? AND allowed = 1",
            (username,),
        ).fetchall()
        found.update(row["permission_key"] for row in rows)
    finally:
        conn.close()

    return found


def get_effective_permissions(user):
    """مجموعه نهایی کلیدهای مجوز مؤثر برای یک کاربر."""
    if not user:
        return set()
    if is_superadmin(user):
        return set(catalog.ALL_PERMISSIONS)

    username = str(_row_value(user, "username", "") or "")
    version = _row_value(user, "permissions_version", 0)
    role = str(_row_value(user, "role", "") or "")
    legacy_csv = str(_row_value(user, "permissions", "") or "")
    if username:
        cache_key = (username, str(version), legacy_csv)
    else:
        cache_key = (
            f"role:{role}", str(version), legacy_csv,
            tuple(DEFAULTS.get(role, [])),
        )
    now = time.monotonic()
    cached = _permission_cache.get(cache_key)
    if cached and now - cached[0] < _CACHE_TTL_SECONDS:
        return set(cached[1])

    if username:
        raw = _load_explicit_permissions(username)
        result = expand_permissions(raw)
    else:
        raw = _split_legacy(_row_value(user, "permissions", ""))
        if not raw:
            raw = DEFAULTS.get(_row_value(user, "role", ""), [])
        result = expand_permissions(raw)

    _permission_cache[cache_key] = (now, frozenset(result))
    return result


def get_user_permissions(user):
    """سازگاری با API قدیمی: فهرست مرتب کلیدهای مؤثر."""
    return sorted(get_effective_permissions(user))


def get_explicit_permissions(user):
    """مجوزهای صریح ثبت‌شده برای نمایش/ویرایش در فرم مدیریت."""
    if not user:
        return set()
    if is_superadmin(user):
        return set(catalog.ALL_PERMISSIONS)
    username = str(_row_value(user, "username", "") or "")
    raw = _load_explicit_permissions(username)
    return {
        catalog.LEGACY_ALIASES.get(str(key), str(key))
        for key in raw if key
    }


def has_permission(user, permission):
    """بررسی مجوز؛ بدون مجوز صریح، دسترسی داده نمی‌شود (جز مدیر اصلی)."""
    if not user or not permission:
        return False
    if is_superadmin(user):
        return True

    key = catalog.LEGACY_ALIASES.get(permission, permission)
    effective = get_effective_permissions(user)

    if key == "exports.data":
        return "exports.data" in effective or any(
            item.endswith(".export") for item in effective
        )
    if key in effective:
        return True
    if key.endswith(".export") and "exports.data" in effective:
        return True
    if key == "profile.view" and "profile.edit" in effective:
        return True
    section = key.split(".", 1)[0]
    if f"{section}.manage" in effective:
        return True
    return False


def has_any_permission(user, permissions):
    return any(has_permission(user, permission) for permission in permissions)


def require_permission(user, permission):
    if not has_permission(user, permission):
        raise PermissionError("مجوز لازم برای این عملیات را ندارید.")
    return True


def can_view_tab(user, module_path):
    permission = catalog.TAB_PERMISSIONS.get(module_path)
    if not permission:
        return is_superadmin(user)
    return has_permission(user, permission)


def can_manage_user(actor, target):
    """مدیر فرعی نمی‌تواند مدیر اصلی یا حساب مدیریتی بالاتر را تغییر دهد."""
    if not actor or not target:
        return False
    if is_superadmin(actor):
        return True
    if not has_permission(actor, "users.edit") and not has_permission(actor, "users.permissions"):
        return False
    return not is_superadmin(target) and _row_value(target, "role") != "admin"


# ----------------------------------------------------------------------
# کاتالوگ
# ----------------------------------------------------------------------
def _catalog_items():
    items = []
    order = 0
    for category, title, entries in catalog.PERMISSION_GROUPS:
        for key, label, help_text in entries:
            items.append({
                "key": key,
                "label": label,
                "category": category,
                "category_label": title,
                "help_text": help_text,
                "sort_order": order,
                "active": 1,
                "is_system": 1,
            })
            order += 1
    return items


def _ensure_catalog(cur):
    now = _now()
    for item in _catalog_items():
        cur.execute("""
            INSERT INTO permissions
                (key, label, category, help_text, sort_order, active,
                 is_system, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                label = excluded.label,
                category = excluded.category,
                help_text = excluded.help_text,
                sort_order = excluded.sort_order,
                active = excluded.active
        """, (
            item["key"], item["label"], item["category"],
            item["help_text"], item["sort_order"], item["active"],
            item["is_system"], now,
        ))


def _database_permission_keys():
    """کلیدهای مجاز تعریف‌شده در پایگاه داده (شامل مجوزهای سفارشی فعال)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT key FROM permissions WHERE active = 1"
        ).fetchall()
        return {row["key"] for row in rows}
    finally:
        conn.close()


def _writable_keys(keys):
    known = catalog.PERMISSION_KEYS | _database_permission_keys()
    return [key for key in keys if key in known]


def _grant_many(cur, username, keys, granted_by="system"):
    now = _now()
    for key in _writable_keys(expand_permissions(keys)):
        cur.execute("""
            INSERT INTO user_permissions
                (username, permission_key, allowed, granted_by, granted_at)
            VALUES (?, ?, 1, ?, ?)
            ON CONFLICT(username, permission_key) DO UPDATE SET
                allowed = 1, granted_by = excluded.granted_by,
                granted_at = excluded.granted_at
        """, (username, key, granted_by, now))


def bootstrap_permissions(conn):
    """کاتالوگ را ثبت و داده قدیمی را یک‌بار به مدل جدید مهاجرت می‌دهد."""
    cur = conn.cursor()
    _ensure_catalog(cur)

    marker = cur.execute(
        "SELECT value FROM app_settings WHERE key = 'permissions_v2_migrated'"
    ).fetchone()
    migrated = bool(marker and marker["value"] == "1")

    admins = cur.execute(
        "SELECT id, username FROM users WHERE role = 'admin' ORDER BY id"
    ).fetchall()
    if admins:
        # فقط اولین مدیر، مدیر اصلی است؛ بقیه مجوز کامل صریح می‌گیرند.
        cur.execute(
            "UPDATE users SET is_superadmin = 0 WHERE role = 'admin'"
        )
        cur.execute(
            "UPDATE users SET is_superadmin = 1 WHERE id = ?",
            (admins[0]["id"],),
        )

    if not migrated:
        admin_usernames = {row["username"] for row in admins}
        for index, admin in enumerate(admins):
            if index == 0:
                continue
            delegated = [
                key for key in catalog.ALL_PERMISSIONS
                if key not in catalog.SUPERADMIN_ONLY_PERMISSIONS
            ]
            _grant_many(cur, admin["username"], delegated,
                        granted_by=admins[0]["username"])

        users = cur.execute(
            "SELECT * FROM users WHERE role != 'admin'"
        ).fetchall()
        for user in users:
            username = user["username"]
            existing = cur.execute(
                "SELECT 1 FROM user_permissions WHERE username = ? LIMIT 1",
                (username,),
            ).fetchone()
            legacy = _split_legacy(user["permissions"])
            if existing:
                keys = [row["permission_key"] for row in cur.execute(
                    "SELECT permission_key FROM user_permissions WHERE username = ?",
                    (username,),
                )]
            elif legacy:
                keys = legacy
            else:
                keys = DEFAULTS.get(user["role"], [])
            _grant_many(cur, username, keys, granted_by="migration")
            if username not in admin_usernames:
                cur.execute(
                    "UPDATE users SET permissions_version = "
                    "COALESCE(permissions_version, 1) + 1 WHERE username = ?",
                    (username,),
                )

        cur.execute("""
            INSERT INTO app_settings (key, value, updated_at)
            VALUES ('permissions_v2_migrated', '1', ?)
            ON CONFLICT(key) DO UPDATE SET
                value = '1', updated_at = excluded.updated_at
        """, (_now(),))
    elif admins:
        # اگر مدیر اصلی حذف/تنزل شده باشد، حساب مدیر فعال را ارتقا می‌دهیم.
        current = cur.execute(
            "SELECT 1 FROM users WHERE is_superadmin = 1 LIMIT 1"
        ).fetchone()
        if not current:
            cur.execute(
                "UPDATE users SET is_superadmin = 1 WHERE id = ?",
                (admins[0]["id"],),
            )

    # نسخه قدیمی دسترسی نقش را به‌صورت ضمنی اعمال می‌کرد؛ کاربرانی که فقط
    # مجوزهای پراکنده قدیمی را داشتند نباید امکان ورود را از دست بدهند.
    legacy_union = cur.execute(
        "SELECT value FROM app_settings WHERE key = 'permissions_v2_legacy_union'"
    ).fetchone()
    if not (legacy_union and legacy_union["value"] == "1"):
        for user in cur.execute(
            "SELECT username, role FROM users WHERE role != 'admin' "
            "AND COALESCE(is_superadmin, 0) = 0 AND NOT EXISTS ("
            "SELECT 1 FROM user_permissions p WHERE p.username = users.username "
            "AND p.permission_key = 'app.login')"
        ).fetchall():
            keys = [
                row["permission_key"] for row in cur.execute(
                    "SELECT permission_key FROM user_permissions WHERE username = ?",
                    (user["username"],),
                )
            ]
            keys.extend(DEFAULTS.get(user["role"], []))
            _grant_many(cur, user["username"], keys, granted_by="migration")
            cur.execute(
                "UPDATE users SET permissions_version = "
                "COALESCE(permissions_version, 1) + 1 WHERE username = ?",
                (user["username"],),
            )
        cur.execute("""
            INSERT INTO app_settings (key, value, updated_at)
            VALUES ('permissions_v2_legacy_union', '1', ?)
            ON CONFLICT(key) DO UPDATE SET
                value = '1', updated_at = excluded.updated_at
        """, (_now(),))

    conn.commit()


def list_permission_groups(include_inactive=False):
    """گروه‌های مجوز برای فرم مدیریت؛ از پایگاه داده و با fallback کاتالوگ."""
    rows = []
    try:
        conn = get_connection()
        try:
            sql = ("SELECT key, label, category, help_text, sort_order, "
                   "active, is_system FROM permissions")
            if not include_inactive:
                sql += " WHERE active = 1"
            sql += " ORDER BY category, sort_order, label"
            rows = conn.execute(sql).fetchall()
        finally:
            conn.close()
    except Exception:
        rows = []

    if not rows:
        rows = _catalog_items()

    grouped = []
    seen = set()
    for row in rows:
        category = row["category"]
        if category not in seen:
            seen.add(category)
            grouped.append({
                "category": category,
                "title": catalog.CATEGORY_LABELS.get(category, category),
                "items": [],
            })
        grouped[-1]["items"].append({
            "key": row["key"],
            "label": row["label"],
            "help_text": row["help_text"] or "",
            "active": bool(row["active"]),
            "is_system": bool(row["is_system"]),
        })
    return grouped


def add_custom_permission(actor, key, label, category="custom", help_text=""):
    """تعریف مجوز جدید توسط مدیر اصلی؛ برای توسعه‌های آینده."""
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    if not is_superadmin(actor):
        raise PermissionError("فقط مدیر اصلی می‌تواند مجوز جدید تعریف کند.")
    key = (key or "").strip().lower().replace(" ", "_")
    label = (label or "").strip()
    if not _KEY_RE.match(key):
        raise ValueError("کلید مجوز باید با حرف شروع شود و فقط حروف کوچک، عدد، نقطه، خط تیره و زیرخط داشته باشد.")
    if not label:
        raise ValueError("عنوان مجوز الزامی است.")
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            INSERT INTO permissions
                (key, label, category, help_text, sort_order, active,
                 is_system, created_at)
            VALUES (?, ?, ?, ?, 9999, 1, 0, ?)
        """, (key, label, category or "custom", help_text, _now()))
        from electrocalc.core import audit
        audit.log_action(
            _row_value(actor, "username", ""), "permission_create",
            "permission", key,
            f"تعریف مجوز سفارشی: {label}",
            connection=conn, commit=False,
        )
        conn.commit()
        _invalidate_cache()
        return key
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ----------------------------------------------------------------------
# اختصاص مجوز به کاربر
# ----------------------------------------------------------------------
def _write_user_permissions(username, keys, granted_by="system",
                            connection=None, commit=True):
    normalized = sorted(set(_writable_keys(expand_permissions(keys))))
    owns_connection = connection is None
    conn = connection or get_connection()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM user_permissions WHERE username = ?", (username,))
        now = _now()
        for key in normalized:
            cur.execute("""
                INSERT INTO user_permissions
                    (username, permission_key, allowed, granted_by, granted_at)
                VALUES (?, ?, 1, ?, ?)
            """, (username, key, granted_by, now))
        # ستون قدیمی فقط برای سازگاری ابزارهای قدیمی نگه داشته می‌شود.
        cur.execute(
            "UPDATE users SET permissions = ?, permissions_version = "
            "COALESCE(permissions_version, 1) + 1, updated_at = ? "
            "WHERE username = ?",
            (",".join(normalized), now, username),
        )
        if commit:
            conn.commit()
    finally:
        if owns_connection:
            conn.close()
    if commit:
        _invalidate_cache(username)
    return normalized


def set_permissions(username, perms_list):
    """Compatibility API; authorization is identical to managed updates."""
    from electrocalc.auth import security
    actor = security.require_actor()
    return bool(set_permissions_managed(actor, username, perms_list))


def set_permissions_managed(actor, username, perms_list, connection=None,
                            commit=True):
    """تغییر مجوز با کنترل ارتقای سطح دسترسی و ثبت Audit."""
    from electrocalc.auth import security
    actor = security.require_actor(actor)
    owns_connection = connection is None
    conn = connection or get_connection()
    try:
        if commit:
            conn.execute("BEGIN IMMEDIATE")
        target = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        if not target:
            raise ValueError("کاربر پیدا نشد.")
        if not can_manage_user(actor, target):
            raise PermissionError("اجازه تغییر این حساب را ندارید.")
        if not is_superadmin(actor) and not has_permission(actor, "users.permissions"):
            raise PermissionError("مجوز تغییر مجوزها را ندارید.")

        requested = expand_permissions(perms_list)
        actor_perms = get_effective_permissions(actor)
        if not is_superadmin(actor):
            forbidden = requested - actor_perms
            forbidden |= requested & catalog.SUPERADMIN_ONLY_PERMISSIONS
            if forbidden:
                raise PermissionError(
                    "نمی‌توانید مجوزی بالاتر از اختیارات خود اعطا کنید: "
                    + ", ".join(sorted(forbidden)[:5])
                )

        old = sorted(get_effective_permissions(target))
        normalized = _write_user_permissions(
            username, requested, granted_by=_row_value(actor, "username", ""),
            connection=conn, commit=False,
        )
        from electrocalc.core import audit
        audit.log_action(
            _row_value(actor, "username", ""), "permission_change",
            "user", _row_value(target, "id"),
            f"تغییر مجوزهای {username}",
            old_value=",".join(old), new_value=",".join(normalized),
            connection=conn, commit=False,
        )
        if commit:
            conn.commit()
            _invalidate_cache(username)
        return normalized
    except Exception:
        if commit:
            conn.rollback()
            _invalidate_cache(username)
        raise
    finally:
        if owns_connection:
            conn.close()


def clear_permissions(username):
    from electrocalc.auth import security
    actor = security.require_actor()
    return set_permissions_managed(actor, username, [])


def count_permissions():
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT COUNT(*) AS c FROM permissions WHERE active = 1"
        ).fetchone()["c"]
    finally:
        conn.close()
