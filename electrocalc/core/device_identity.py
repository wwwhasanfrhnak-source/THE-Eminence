"""هویت دستگاه — جفت‌کلید Ed25519 اختصاصی هر نصب + Device ID پایدار.

Device ID از اثرانگشت کلید عمومی ساخته می‌شود و به MAC/سریال هارد وابسته
نیست. کلید خصوصی با DPAPI ویندوز محافظت و فقط در پوشه داده برنامه نگهداری
می‌شود؛ هرگز وارد فایل .ecacc یا دیتابیس نمی‌شود.

فایل ذخیره: ``<data_dir>/device_identity.bin`` با ساختار
``version(1B) | dpapi_blob`` که داخل blob این JSON است::

    {"created_at": iso, "private_key": PEM, "public_key": PEM}
"""

from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import os
import secrets
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from electrocalc.utils.paths import data_dir

_FILE_NAME = "device_identity.bin"
_FORMAT_VERSION = 1
_DEVICE_PREFIX = "EC-"


class DeviceIdentityError(RuntimeError):
    """خطای خواندن/ساخت هویت دستگاه."""


# ----------------------------------------------------------------------
# DPAPI — محافظت کلید خصوصی در سطح کاربر ویندوز
# ----------------------------------------------------------------------
class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD),
                ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi_protect(data: bytes) -> bytes:
    """CryptProtectData — فقط همان کاربر ویندوز روی همان سیستم می‌تواند باز کند."""
    if os.name != "nt":
        raise DeviceIdentityError(
            "حفاظت DPAPI فقط روی ویندوز پشتیبانی می‌شود.")
    blob_in = _DATA_BLOB(len(data),
                         ctypes.cast(ctypes.create_string_buffer(data, len(data)),
                                     ctypes.POINTER(ctypes.c_char)))
    blob_out = _DATA_BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(blob_in), None, None, None, None, 0,
            ctypes.byref(blob_out)):
        raise DeviceIdentityError("CryptProtectData ناموفق بود.")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def _dpapi_unprotect(data: bytes) -> bytes:
    if os.name != "nt":
        raise DeviceIdentityError(
            "بازکردن کلید DPAPI فقط روی ویندوز پشتیبانی می‌شود.")
    blob_in = _DATA_BLOB(len(data),
                         ctypes.cast(ctypes.create_string_buffer(data, len(data)),
                                     ctypes.POINTER(ctypes.c_char)))
    blob_out = _DATA_BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0,
            ctypes.byref(blob_out)):
        raise DeviceIdentityError(
            "بازکردن کلید دستگاه ناموفق بود؛ احتمالاً فایل روی سیستم/"
            "کاربر دیگری ساخته شده یا خراب است. برای ساخت هویت جدید، "
            "فایل device_identity.bin را حذف کنید (Device ID تغییر می‌کند).")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


# ----------------------------------------------------------------------
# هویت
# ----------------------------------------------------------------------
_identity_cache = None


def _key_path() -> Path:
    return Path(data_dir()) / _FILE_NAME


def _public_raw(pub_pem: bytes) -> bytes:
    pub = serialization.load_pem_public_key(pub_pem)
    return pub.public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )


def device_id_from_public(pub_pem: bytes) -> str:
    """Device ID = EC- + ۲۴ کاراکتر hex از SHA-256 کلید عمومی."""
    digest = hashlib.sha256(_public_raw(pub_pem)).hexdigest()[:24].upper()
    return f"{_DEVICE_PREFIX}{digest}"


def _load_or_create() -> dict:
    global _identity_cache
    if _identity_cache is not None:
        return _identity_cache

    path = _key_path()
    if path.exists():
        try:
            raw = path.read_bytes()
            if not raw or raw[0] != _FORMAT_VERSION:
                raise DeviceIdentityError("نسخه فایل هویت پشتیبانی نمی‌شود.")
            blob = _dpapi_unprotect(raw[1:])
            payload = json.loads(blob.decode("utf-8"))
            priv = serialization.load_pem_private_key(
                payload["private_key"].encode("utf-8"), password=None)
            pub_pem = payload["public_key"].encode("utf-8")
            _identity_cache = {
                "private_key": priv,
                "public_key_pem": pub_pem,
                "created_at": payload.get("created_at", ""),
            }
            return _identity_cache
        except DeviceIdentityError:
            raise
        except Exception as exc:
            raise DeviceIdentityError(
                "فایل هویت دستگاه خراب است. برای ساخت هویت جدید، "
                "device_identity.bin را حذف کنید (Device ID تغییر می‌کند)."
            ) from exc

    priv = Ed25519PrivateKey.generate()
    priv_pem = priv.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("utf-8")
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    created_at = datetime.now().isoformat(timespec="seconds")
    payload = json.dumps({
        "created_at": created_at,
        "private_key": priv_pem,
        "public_key": pub_pem.decode("utf-8"),
    }, ensure_ascii=False).encode("utf-8")

    protected = bytes([_FORMAT_VERSION]) + _dpapi_protect(payload)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(protected)
    os.replace(tmp, path)

    _identity_cache = {
        "private_key": priv,
        "public_key_pem": pub_pem,
        "created_at": created_at,
    }
    return _identity_cache


def get_device_id() -> str:
    """شناسه دستگاه پایدار این نصب (EC-…)."""
    return device_id_from_public(_load_or_create()["public_key_pem"])


def get_public_key_pem() -> bytes:
    return _load_or_create()["public_key_pem"]


def get_public_key_b64() -> str:
    return base64.b64encode(_public_raw(get_public_key_pem())).decode("ascii")


def get_key_created_at() -> str:
    return _load_or_create()["created_at"]


def sign(data: bytes) -> str:
    """امضای Ed25519 با کلید خصوصی دستگاه؛ خروجی base64."""
    sig = _load_or_create()["private_key"].sign(data)
    return base64.b64encode(sig).decode("ascii")


def public_key_from_b64(b64: str):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PublicKey,
    )
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(b64))


def verify_with_public(pub_b64: str, data: bytes, signature_b64: str) -> bool:
    """اعتبارسنجی امضا با کلید عمومی صادرکننده (base64 خام ۳۲بایتی)."""
    try:
        public_key_from_b64(pub_b64).verify(
            base64.b64decode(signature_b64), data)
        return True
    except Exception:
        return False


def fingerprint() -> str:
    """اثر انگشت SHA-256 کلید عمومی برای نمایش/مرور."""
    return "sha256:" + hashlib.sha256(
        _public_raw(get_public_key_pem())).hexdigest()


def reset_cache_for_tests() -> None:
    """فقط برای تست‌ها: پاک‌کردن کش حافظه‌ای هویت."""
    global _identity_cache
    _identity_cache = None
