"""کلید صادرکننده ECACC — جدا از Device Identity.

معماری اعتماد:
- ``TRUSTED_ISSUER_PUBLIC_KEY_B64``: کلید عمومی صادرکننده که در سورس
  کامپایل می‌شود و تنها مبنای اعتبارسنجی امضای فایل‌های .ecacc است.
- کلید خصوصی صادرکننده **هرگز** داخل سورس، دیتابیس، فایل .ecacc یا
  داده‌های کاربر قرار نمی‌گیرد. فقط مدیر صادرکننده آن را دارد.

نگهداری کلید خصوصی (``issuer_private.eciss`` در پوشه داده):
- فایل = ``salt(16B) + Fernet token``؛ کلید Fernet از
  PBKDF2-HMAC-SHA256 (۲۰۰هزار iteration) با گذرواژه مدیرderive می‌شود.
- payload داخل token: ``private_key``/``public_key`` به‌صورت PEM +
  ``created_at`` + ``key_id``.
- اگر فایل نباشد یا گذرواژه اشتباه باشد، Export متوقف می‌شود.

چرخش کلید: جفت‌کلید جدید بسازید، ``TRUSTED_ISSUER_PUBLIC_KEY_B64`` را در
نسخه بعدی برنامه به‌روز کنید و فایل خصوصی جدید را به مدیران جدید بدهید.
فایل‌های قدیمی با کلید قبلی دیگر پذیرفته نمی‌شوند (مگر کلید قبلی هم
در فهرست trust باشد — در نسخه فعلی فقط یک کلید trusted است).

تولید فایل کلید (فقط مدیر، روی سیستم خودش)::

    python -m electrocalc.core.issuer_keys --out issuer_private.eciss
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from datetime import datetime
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from electrocalc.utils.paths import data_dir

# ----------------------------------------------------------------------
# کلید عمومی مورد اعتماد — تنها مبنای verify امضا در Import
# ----------------------------------------------------------------------
# ECISS-2 — چرخش ۲۰۲۶-۱۲-۱۳ پس از فرض افشای ECISS-1؛ کلید خصوصی فقط
# نزد مدیر صادرکننده است و در هیچ فایل توزیعی قرار نمی‌گیرد.
TRUSTED_ISSUER_PUBLIC_KEY_B64 = "4l/LmmwJdN6lAOs6NVJ1jHmNujcWnFEmBa5tlDGPIis="
TRUSTED_ISSUER_KEY_ID = "eciss-e89ef7a5bb988f6b"

_KEY_FILE_NAME = "issuer_private.eciss"
_ITERATIONS = 200_000
_SALT_LEN = 16


class IssuerKeyError(RuntimeError):
    """خطای دسترسی به کلید خصوصی/عمومی صادرکننده."""


def trusted_public_key_b64() -> str:
    return TRUSTED_ISSUER_PUBLIC_KEY_B64


def _set_trusted_public_key_b64_for_tests(b64: str) -> None:
    """فقط برای تست: جایگزینی موقت کلید trusted."""
    global TRUSTED_ISSUER_PUBLIC_KEY_B64
    TRUSTED_ISSUER_PUBLIC_KEY_B64 = b64


def issuer_key_path() -> Path:
    """مسیر فایل کلید خصوصی صادرکننده در پوشه داده همین نصب."""
    return Path(data_dir()) / _KEY_FILE_NAME


def issuer_key_id() -> str:
    """شناسه کوتاه کلید trusted برای ثبت در payload."""
    return TRUSTED_ISSUER_KEY_ID


def _raw_public_from_b64(b64: str) -> bytes:
    return base64.b64decode(b64)


def verify_issuer(data: bytes, signature_b64: str) -> bool:
    """اعتبارسنجی امضا فقط با کلید عمومی trusted برنامه."""
    try:
        pub = Ed25519PublicKey.from_public_bytes(
            _raw_public_from_b64(TRUSTED_ISSUER_PUBLIC_KEY_B64))
        pub.verify(base64.b64decode(signature_b64), data)
        return True
    except Exception:
        return False


# ----------------------------------------------------------------------
# فایل کلید خصوصی — رمزنگاری با گذرواژه مدیر
# ----------------------------------------------------------------------
def _fernet(passphrase: str, salt: bytes):
    from cryptography.fernet import Fernet
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32, salt=salt,
        iterations=_ITERATIONS)
    key = base64.urlsafe_b64encode(kdf.derive(passphrase.encode("utf-8")))
    return Fernet(key)


def generate_issuer_keypair(passphrase: str, path) -> dict:
    """ساخت جفت‌کلید جدید و نوشتن فایل خصوصی رمزنگاری‌شده.

    ``passphrase``: گذرواژه فایل کلید (حداقل ۶ کاراکتر) — باید به‌خاطر
    سپرده شود؛ فراموشی آن = غیرقابل‌بازیابی کلید خصوصی.
    """
    if not passphrase or len(passphrase) < 6:
        raise IssuerKeyError("گذرواژه کلید خصوصی باید حداقل ۶ کاراکتر باشد.")
    priv = Ed25519PrivateKey.generate()
    priv_pem = priv.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()).decode("utf-8")
    pub_raw = priv.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo).decode("utf-8")
    key_id = "eciss-" + hashlib.sha256(pub_raw).hexdigest()[:16]
    payload = json.dumps({
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "key_id": key_id,
        "private_key": priv_pem,
        "public_key": pub_pem,
    }, ensure_ascii=False).encode("utf-8")

    salt = secrets.token_bytes(_SALT_LEN)
    blob = salt + _fernet(passphrase, salt).encrypt(payload)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(blob)
    os.replace(tmp, path)
    return {"key_id": key_id,
            "public_key_b64": base64.b64encode(pub_raw).decode("ascii"),
            "path": str(path)}


def load_issuer_private_key(passphrase: str):
    """خواندن کلید خصوصی صادرکننده از فایل رمزنگاری‌شده.

    خطاها: فایل نیست → IssuerKeyError با راهنمای راه‌اندازی؛
    گذرواژه اشتباه/فایل خراب → IssuerKeyError (بدون جزئیات حساس).
    """
    path = issuer_key_path()
    if not path.exists():
        raise IssuerKeyError(
            "کلید خصوصی صادرکننده روی این سیستم نیست "
            f"({path.name} در پوشه داده یافت نشد). فایل "
            "issuer_private.eciss را از مدیر صادرکننده دریافت و در "
            "پوشه داده برنامه قرار دهید.")
    blob = path.read_bytes()
    if len(blob) <= _SALT_LEN + 20:
        raise IssuerKeyError("فایل کلید صادرکننده خراب است.")
    salt, token = blob[:_SALT_LEN], blob[_SALT_LEN:]
    try:
        raw = _fernet(passphrase or "", salt).decrypt(token)
        data = json.loads(raw.decode("utf-8"))
        return serialization.load_pem_private_key(
            data["private_key"].encode("utf-8"), password=None)
    except IssuerKeyError:
        raise
    except Exception as exc:
        raise IssuerKeyError(
            "گذرواژه کلید خصوصی اشتباه است یا فایل کلید خراب شده.") from exc


def issuer_key_status() -> dict:
    """وضعیت دسترسی به کلید خصوصی برای نمایش در UI (بدون افشای محتوا)."""
    path = issuer_key_path()
    return {
        "key_file_exists": path.exists(),
        "key_file_path": str(path),
        "trusted_key_id": TRUSTED_ISSUER_KEY_ID,
    }


def _main():
    """تولید جفت‌کلید صادرکننده — فقط برای مدیر، بدون ذخیره در Git."""
    import argparse
    import getpass

    parser = argparse.ArgumentParser(
        description="تولید کلید صادرکننده ECACC")
    parser.add_argument("--out", default=str(issuer_key_path()),
                        help="مسیر خروجی issuer_private.eciss")
    args = parser.parse_args()

    pass1 = getpass.getpass("گذرواژه کلید خصوصی (حداقل ۶ کاراکتر): ")
    pass2 = getpass.getpass("تکرار گذرواژه: ")
    if pass1 != pass2:
        raise SystemExit("گذرواژه‌ها یکسان نیستند.")
    info = generate_issuer_keypair(pass1, args.out)
    print(f"key_id: {info['key_id']}")
    print(f"public_key_b64: {info['public_key_b64']}")
    print("نکته: این کلید عمومی باید با TRUSTED_ISSUER_PUBLIC_KEY_B64 "
          "در سورس برنامه یکی باشد.")
    print(f"فایل خصوصی در: {info['path']}")


if __name__ == "__main__":
    _main()
