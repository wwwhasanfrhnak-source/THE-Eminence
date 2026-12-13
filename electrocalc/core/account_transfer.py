"""خروجی/ورودی رمزنگاری‌شده حساب کاربری برای انتقال از راه دور."""

import base64
import json
import secrets

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from electrocalc.data.database import get_connection

_SALT_LEN = 16
_ITERATIONS = 200_000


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


def export_account(username: str, passphrase: str, path: str) -> dict:
    """خروجی رمزنگاری‌شده حساب + مجوزها در یک فایل."""
    if not passphrase or len(passphrase) < 6:
        raise ValueError("گذرواژه فایل باید حداقل ۶ کاراکتر باشد.")
    conn = get_connection()
    try:
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        if user is None:
            raise ValueError("کاربر یافت نشد.")
        perms = conn.execute(
            "SELECT * FROM user_permissions WHERE username = ?",
            (username,),
        ).fetchall()
        payload = {
            "user": dict(user),
            "permissions": [dict(r) for r in perms],
            "exported_at": __import__("datetime").datetime.now().isoformat(),
        }
    finally:
        conn.close()

    token = encrypt_bytes(
        json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        passphrase,
    )
    with open(path, "wb") as fh:
        fh.write(token)
    return {"username": username, "path": path}


def import_account(path: str, passphrase: str) -> str:
    """ورود فایل حساب؛ نام کاربری واردشده را برمی‌گرداند."""
    with open(path, "rb") as fh:
        blob = fh.read()
    try:
        raw = decrypt_bytes(blob, passphrase)
        payload = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("فایل حساب نامعتبر است.") from exc

    _apply_account_payload(payload)
    return payload["user"]["username"]


def _apply_account_payload(payload) -> None:
    """نوشتن کاربر و مجوزهای حساب منتقل‌شده در دیتابیس محلی."""
    if not isinstance(payload, dict):
        raise ValueError("داده منتقل‌شده معتبر نیست.")
    user = payload.get("user")
    if not isinstance(user, dict) or not user.get("username"):
        raise ValueError("حساب کاربری در فایل وجود ندارد.")
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.cursor()
        ucols = {
            row[1] for row in cursor.execute("PRAGMA table_info(users)")
        }
        safe_user = {k: v for k, v in user.items() if k in ucols}
        names = list(safe_user)
        if "username" not in names or "password_hash" not in names:
            raise ValueError("ساختار حساب کاربری ناقص است.")
        cursor.execute(
            f"INSERT OR REPLACE INTO users ({', '.join(names)}) "
            f"VALUES ({', '.join('?' for _ in names)})",
            [safe_user[n] for n in names],
        )
        username = safe_user["username"]
        pcols = {
            row[1]
            for row in cursor.execute(
                "PRAGMA table_info(user_permissions)"
            )
        }
        cursor.execute(
            "DELETE FROM user_permissions WHERE username = ?",
            (username,),
        )
        for perm in payload.get("permissions") or []:
            if not isinstance(perm, dict):
                continue
            row = {k: v for k, v in perm.items() if k in pcols}
            if "username" not in row or "permission_key" not in row:
                continue
            row["username"] = username
            names = list(row)
            cursor.execute(
                f"INSERT INTO user_permissions ({', '.join(names)}) "
                f"VALUES ({', '.join('?' for _ in names)})",
                [row[n] for n in names],
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
