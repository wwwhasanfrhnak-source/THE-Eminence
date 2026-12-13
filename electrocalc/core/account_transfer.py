"""خروجی/ورودی رمزنگاری‌شده حساب کاربری — فرمت ECACC v2 + سازگاری v1.

فایل ``.ecacc`` شامل حساب کاربری، هش رمز، تمام مجوزها، قفل دستگاه
اختیاری و امضای دیجیتال دستگاه صادرکننده است.

رمزنگاری: PBKDF2-HMAC-SHA256 (۲۰۰هزار iteration) + Fernet.
امضا: Ed25519 با **کلید خصوصی صادرکننده** (issuer_keys) — کلید دستگاه
هرگز امضای فایل نیست. اعتبارسنجی فقط با TRUSTED_ISSUER_PUBLIC_KEY که در
برنامه کامپایل شده انجام می‌شود؛ ``issuer.public_key`` داخل payload
صرفاً اطلاعاتی است.

حالت‌های حساب (``account_mode``):
* ``standard`` — بدون قفل دستگاه؛ فایل فقط یک‌بار در همین نصب مصرف می‌شود.
* ``device`` — فقط روی Device ID مقصد قابل Import است (قفل سخت‌افزاری).
* ``org`` — مانند device + ثبت فعال‌سازی سازمانی در تاریخچه دستگاه‌ها.

یک‌بارمصرف: جدول ``consumed_account_files``. توجه: این قفل **فقط محلی**
است؛ بدون سرور مرکزی، استفاده مجدد همان فایل روی دستگاه دیگر فقط با
Device ID متفاوت مسدود می‌شود (برای حالت device/org). مصرف سراسری
نیازمند زیرساخت مرکزی است که فعلاً وجود ندارد.
"""

import base64
import hashlib
import json
import secrets
import sqlite3
import uuid
from datetime import datetime

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from electrocalc.core import device_identity, issuer_keys
from electrocalc.data.database import get_connection

_SALT_LEN = 16
_ITERATIONS = 200_000
FORMAT_NAME = "ecacc"
FORMAT_VERSION = 3
ACCOUNT_MODES = ("standard", "device", "org")


class AccountTransferError(ValueError):
    """خطای انتقال حساب — پیام برای کاربر امن است."""


# ----------------------------------------------------------------------
# لایه رمزنگاری (سازگار با نسخه قبلی)
# ----------------------------------------------------------------------
def _fernet(passphrase: str, salt: bytes) -> Fernet:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=_ITERATIONS,
    )
    key = base64.urlsafe_b64encode(kdf.derive(passphrase.encode("utf-8")))
    return Fernet(key)


def encrypt_bytes(data: bytes, passphrase: str) -> bytes:
    """رمزنگاری داده با گذرواژه؛ خروجی: salt + token."""
    if not passphrase or len(passphrase) < 6:
        raise ValueError("گذرواژه فایل باید حداقل ۶ کاراکتر باشد.")
    salt = secrets.token_bytes(_SALT_LEN)
    return salt + _fernet(passphrase, salt).encrypt(data)


def decrypt_bytes(blob: bytes, passphrase: str) -> bytes:
    """رمزگشایی خروجی encrypt_bytes."""
    if len(blob) <= _SALT_LEN + 20:
        raise ValueError("فایل نامعتبر یا خالی است.")
    salt, token = blob[:_SALT_LEN], blob[_SALT_LEN:]
    try:
        return _fernet(passphrase, salt).decrypt(token)
    except Exception as exc:
        raise ValueError(
            "گذرواژه فایل اشتباه است یا فایل خراب شده."
        ) from exc


# ----------------------------------------------------------------------
# ساختار payload
# ----------------------------------------------------------------------
def _canonical(payload: dict) -> bytes:
    """نمایش کانونیکال برای امضا — بدون فیلد signature."""
    body = {k: v for k, v in payload.items() if k != "signature"}
    return json.dumps(body, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _parse_dt(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def _load_user_and_perms(conn, username: str):
    user = conn.execute(
        "SELECT * FROM users WHERE username = ?", (username,)
    ).fetchone()
    if user is None:
        raise ValueError("کاربر یافت نشد.")
    perms = conn.execute(
        "SELECT * FROM user_permissions WHERE username = ?",
        (username,),
    ).fetchall()
    return dict(user), [dict(r) for r in perms]


# ----------------------------------------------------------------------
# Export
# ----------------------------------------------------------------------
def export_account(username: str, passphrase: str, path: str,
                   target_device_id: str | None = None,
                   account_mode: str = "standard",
                   expires_at: str | None = None,
                   issuer_username: str = "",
                   issuer_passphrase: str | None = None) -> dict:
    """ساخت فایل .ecacc v3 رمزنگاری‌شده و امضاشده توسط صادرکننده.

    ``target_device_id``: شناسه EC-… دستگاه مقصد (الزامی برای device/org).
    ``expires_at``: ISO datetime انقضا (اختیاری).
    ``issuer_passphrase``: گذرواژه فایل کلید خصوصی صادرکننده — بدون آن
    (یا با گذرواژه اشتباه/فایل غایب) Export متوقف می‌شود.
    """
    if account_mode not in ACCOUNT_MODES:
        raise ValueError("حالت حساب نامعتبر است.")
    if account_mode in ("device", "org"):
        target_device_id = str(target_device_id or "").strip()
        if not target_device_id:
            raise ValueError(
                "برای حساب مقید به دستگاه، Device ID مقصد الزامی است.")
    else:
        target_device_id = None
    if expires_at:
        exp = _parse_dt(expires_at)
        if exp is None:
            raise ValueError("تاریخ انقضا نامعتبر است.")
        if exp <= datetime.now():
            raise ValueError("تاریخ انقضا باید در آینده باشد.")

    conn = get_connection()
    try:
        user, perms = _load_user_and_perms(conn, username)
    finally:
        conn.close()

    issuer_device_id = device_identity.get_device_id()

    # امضا فقط با کلید خصوصی صادرکننده — کلید دستگاه هرگز امضای
    # فایل حساب نیست. بدون کلید/گذرواژه صحیح Export انجام نمی‌شود.
    issuer_priv = issuer_keys.load_issuer_private_key(
        issuer_passphrase or "")

    payload = {
        "format": FORMAT_NAME,
        "version": FORMAT_VERSION,
        "file_id": uuid.uuid4().hex,
        "account_mode": account_mode,
        "issued_at": _now(),
        "expires_at": expires_at or None,
        "issuer": {
            "username": issuer_username or "admin",
            "device_id": issuer_device_id,
            # اطلاعاتی است — مبنای اعتماد نیست؛ verify فقط با
            # TRUSTED_ISSUER_PUBLIC_KEY انجام می‌شود.
            "public_key": issuer_keys.trusted_public_key_b64(),
            "key_id": issuer_keys.issuer_key_id(),
        },
        "target_device_id": target_device_id,
        "user": user,
        "permissions": perms,
    }
    payload["signature"] = base64.b64encode(
        issuer_priv.sign(_canonical(payload))).decode("ascii")

    token = encrypt_bytes(
        json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        passphrase,
    )
    with open(path, "wb") as fh:
        fh.write(token)
    return {"username": username, "path": path, "file_id": payload["file_id"]}


# ----------------------------------------------------------------------
# Import — اعتبارسنجی + مصرف اتمیک
# ----------------------------------------------------------------------
def _validate_v2(payload: dict, expected_device_id: str) -> dict:
    """اعتبارسنجی ساختار، امضای صادرکننده، دستگاه و تاریخ — v3.

    امضا فقط با TRUSTED_ISSUER_PUBLIC_KEY بررسی می‌شود؛ فیلد
    ``issuer.public_key`` داخل payload صرفاً اطلاعاتی است و در
    اعتماد نقش ندارد. فایل‌های v2 (امضاشده با کلید دستگاه) به‌خاطر
    VERSION mismatch رد می‌شوند.
    """
    if not isinstance(payload, dict):
        raise AccountTransferError("فایل حساب نامعتبر است.")
    if payload.get("format") != FORMAT_NAME or \
            payload.get("version") != FORMAT_VERSION:
        raise AccountTransferError("نسخه فایل حساب پشتیبانی نمی‌شود.")

    file_id = str(payload.get("file_id") or "").strip()
    if not file_id:
        raise AccountTransferError("شناسه فایل نامعتبر است.")

    mode = payload.get("account_mode") or "standard"
    if mode not in ACCOUNT_MODES:
        raise AccountTransferError("حالت حساب در فایل نامعتبر است.")

    signature = payload.get("signature")
    if not signature:
        raise AccountTransferError("امضای صادرکننده در فایل نیست.")
    if not issuer_keys.verify_issuer(_canonical(payload), signature):
        raise AccountTransferError(
            "امضای فایل نامعتبر است؛ فایل دست‌کاری شده یا جعلی است.")

    exp = _parse_dt(payload.get("expires_at"))
    if exp is not None and exp <= datetime.now():
        raise AccountTransferError("فایل حساب منقضی شده است.")

    target = payload.get("target_device_id")
    if mode in ("device", "org"):
        if not target:
            raise AccountTransferError(
                "این فایل برای قفل دستگاه صادر نشده است.")
        if str(target).strip() != str(expected_device_id).strip():
            raise AccountTransferError(
                "این فایل حساب فقط برای دستگاه دیگری صادر شده است.")

    user = payload.get("user")
    if not isinstance(user, dict) or not user.get("username"):
        raise AccountTransferError("حساب کاربری در فایل وجود ندارد.")
    if not user.get("password_hash"):
        raise AccountTransferError("هش رمز عبور در فایل نیست.")
    perms = payload.get("permissions") or []
    if not isinstance(perms, list):
        raise AccountTransferError("فهرست مجوزها نامعتبر است.")

    return {
        "file_id": file_id,
        "mode": mode,
        "user": user,
        "permissions": perms,
        "issuer": (payload.get("issuer") or {}).get("username") or "",
        "expires_at": payload.get("expires_at"),
    }


def _apply_account_payload(payload, conn, cursor,
                           expected_device_id: str) -> str:
    """اعتبارسنجی + درج اتمیک کاربر، مجوزها، مصرف فایل و فعال‌سازی."""
    info = _validate_v2(payload, expected_device_id)
    username = info["user"]["username"]

    existing = cursor.execute(
        "SELECT 1 FROM users WHERE username = ?", (username,)
    ).fetchone()
    if existing:
        raise AccountTransferError(
            f"کاربری با نام «{username}» از قبل وجود دارد؛ "
            "بدون تأیید مدیر بازنویسی نمی‌شود.")

    consumed = cursor.execute(
        "SELECT 1 FROM consumed_account_files WHERE file_id = ?",
        (info["file_id"],),
    ).fetchone()
    if consumed:
        raise AccountTransferError("این فایل حساب قبلاً استفاده شده است.")

    ucols = {row[1] for row in cursor.execute("PRAGMA table_info(users)")}
    safe_user = {k: v for k, v in info["user"].items() if k in ucols}
    # id و فیلدهای مدیریتی نباید از فایل بیایند — PK محلی حفظ می‌شود
    for guarded in ("id", "is_superadmin"):
        safe_user.pop(guarded, None)
    if info["mode"] in ("device", "org"):
        safe_user["device_restriction"] = 1
        safe_user["bound_device_id"] = expected_device_id
    safe_user["account_mode"] = info["mode"]

    names = list(safe_user)
    if "username" not in names or "password_hash" not in names:
        raise AccountTransferError("ساختار حساب کاربری ناقص است.")
    cursor.execute(
        f"INSERT INTO users ({', '.join(names)}) "
        f"VALUES ({', '.join('?' for _ in names)})",
        [safe_user[n] for n in names],
    )

    pcols = {row[1] for row in
             cursor.execute("PRAGMA table_info(user_permissions)")}
    # فقط مجوزهای شناخته‌شده کاتالوگ پذیرفته می‌شوند
    from electrocalc.auth import catalog
    allowed_keys = set(catalog.ALL_PERMISSIONS)
    for perm in info["permissions"]:
        if not isinstance(perm, dict):
            continue
        row = {k: v for k, v in perm.items() if k in pcols}
        row.pop("id", None)
        key = row.get("permission_key")
        if not key or key not in allowed_keys:
            continue
        row["username"] = username
        row["allowed"] = 1 if int(row.get("allowed", 1) or 0) else 0
        names = list(row)
        cursor.execute(
            f"INSERT OR REPLACE INTO user_permissions "
            f"({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})",
            [row[n] for n in names],
        )

    now = _now()
    cursor.execute(
        "INSERT INTO consumed_account_files "
        "(file_id, device_id, username, issuer, account_mode, consumed_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (info["file_id"], expected_device_id, username,
         info["issuer"], info["mode"], now),
    )
    if info["mode"] in ("device", "org"):
        cursor.execute(
            "INSERT INTO account_device_activations "
            "(username, device_id, account_mode, file_id, issuer, "
            "status, activated_at) VALUES (?, ?, ?, ?, ?, 'active', ?)",
            (username, expected_device_id, info["mode"],
             info["file_id"], info["issuer"], now),
        )
        cursor.execute(
            "INSERT OR REPLACE INTO user_devices "
            "(username, platform, device_id, device_name, status, "
            "first_seen, last_seen, approved_by) "
            "VALUES (?, 'windows', ?, 'دستگاه فعال‌شده با ECACC', "
            "'allowed', ?, ?, ?)",
            (username, expected_device_id, now, now, info["issuer"]),
        )
    return username


def _legacy_file_id(raw: bytes) -> str:
    return "legacy-" + hashlib.sha256(raw).hexdigest()[:32]


def _apply_legacy_payload(payload: dict, conn, cursor,
                          expected_device_id: str, raw: bytes) -> str:
    """سازگاری با فایل‌های v1 (بدون امضا/دستگاه) — حالت standard."""
    if not isinstance(payload, dict):
        raise AccountTransferError("داده منتقل‌شده معتبر نیست.")
    user = payload.get("user")
    if not isinstance(user, dict) or not user.get("username"):
        raise AccountTransferError("حساب کاربری در فایل وجود ندارد.")
    file_id = _legacy_file_id(raw)

    existing = cursor.execute(
        "SELECT 1 FROM users WHERE username = ?",
        (user["username"],),
    ).fetchone()
    if existing:
        raise AccountTransferError(
            f"کاربری با نام «{user['username']}» از قبل وجود دارد.")
    consumed = cursor.execute(
        "SELECT 1 FROM consumed_account_files WHERE file_id = ?",
        (file_id,),
    ).fetchone()
    if consumed:
        raise AccountTransferError("این فایل حساب قبلاً استفاده شده است.")

    ucols = {row[1] for row in cursor.execute("PRAGMA table_info(users)")}
    safe_user = {k: v for k, v in user.items() if k in ucols}
    safe_user.pop("id", None)
    safe_user.pop("is_superadmin", None)
    safe_user["account_mode"] = "standard"
    names = list(safe_user)
    if "username" not in names or "password_hash" not in names:
        raise AccountTransferError("ساختار حساب کاربری ناقص است.")
    cursor.execute(
        f"INSERT INTO users ({', '.join(names)}) "
        f"VALUES ({', '.join('?' for _ in names)})",
        [safe_user[n] for n in names],
    )

    pcols = {row[1] for row in
             cursor.execute("PRAGMA table_info(user_permissions)")}
    from electrocalc.auth import catalog
    allowed_keys = set(catalog.ALL_PERMISSIONS)
    for perm in payload.get("permissions") or []:
        if not isinstance(perm, dict):
            continue
        row = {k: v for k, v in perm.items() if k in pcols}
        row.pop("id", None)
        key = row.get("permission_key")
        if not key or key not in allowed_keys:
            continue
        row["username"] = safe_user["username"]
        names = list(row)
        cursor.execute(
            f"INSERT OR REPLACE INTO user_permissions "
            f"({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})",
            [row[n] for n in names],
        )

    cursor.execute(
        "INSERT INTO consumed_account_files "
        "(file_id, device_id, username, issuer, account_mode, consumed_at) "
        "VALUES (?, ?, ?, 'legacy', 'standard', ?)",
        (file_id, expected_device_id, safe_user["username"], _now()),
    )
    return safe_user["username"]


def import_account(path: str, passphrase: str,
                   expected_device_id: str | None = None) -> str:
    """ورود فایل حساب با اعتبارسنجی کامل و مصرف اتمیک.

    ``expected_device_id``: پیش‌فرض Device ID همین نصب است.
    """
    if expected_device_id is None:
        expected_device_id = device_identity.get_device_id()

    with open(path, "rb") as fh:
        blob = fh.read()
    try:
        raw = decrypt_bytes(blob, passphrase)
    except ValueError:
        raise
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise AccountTransferError("فایل حساب نامعتبر است.") from exc

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.cursor()
        try:
            is_v2 = isinstance(payload, dict) and \
                payload.get("format") == FORMAT_NAME
            if is_v2:
                username = _apply_account_payload(
                    payload, conn, cursor, expected_device_id)
            else:
                username = _apply_legacy_payload(
                    payload, conn, cursor, expected_device_id, raw)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    except sqlite3.OperationalError as exc:
        raise AccountTransferError(
            "فایل در حال استفاده هم‌زمان است؛ دوباره تلاش کنید.") from exc
    finally:
        conn.close()
    return username


# ----------------------------------------------------------------------
# گزارش دستگاه‌ها / تاریخچه برای UI
# ----------------------------------------------------------------------
def list_consumed_files(username: str | None = None,
                        limit: int = 200) -> list[dict]:
    conn = get_connection()
    try:
        if username:
            rows = conn.execute(
                "SELECT * FROM consumed_account_files WHERE username = ? "
                "ORDER BY consumed_at DESC LIMIT ?",
                (username, limit)).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM consumed_account_files "
                "ORDER BY consumed_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_activations(username: str | None = None,
                     limit: int = 200) -> list[dict]:
    conn = get_connection()
    try:
        if username:
            rows = conn.execute(
                "SELECT * FROM account_device_activations "
                "WHERE username = ? ORDER BY activated_at DESC LIMIT ?",
                (username, limit)).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM account_device_activations "
                "ORDER BY activated_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def revoke_activation(activation_id: int, revoked_by: str = "") -> bool:
    """لغو فعال‌سازی دستگاه ECACC — فقط محلی؛ sessionهای باز بلافاصله
    در validate_token با device_restriction/bound_device_id مسدود می‌شوند."""
    conn = get_connection()
    try:
        cur = conn.execute(
            "UPDATE account_device_activations SET status = 'revoked', "
            "revoked_at = ?, revoked_by = ? WHERE id = ? AND "
            "status = 'active'",
            (_now(), revoked_by or "system", activation_id))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()
