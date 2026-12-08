"""برورسانی خودکار برنامه با بررسی SHA-256 و دانلود چند مرحله‌ای."""

import hashlib
import json
import urllib.request
from pathlib import Path

CURRENT_VERSION = "1.0.0"


def check_for_updates(manifest_url: str) -> dict:
    if not manifest_url:
        return {"has_update": False, "message": "آدرس منیفست مشخص نشده است."}

    try:
        req = urllib.request.Request(manifest_url, headers={"User-Agent": "ElectroCalcMobile"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            latest = data.get("version", "1.0.0")
            download_url = data.get("download_url", "")
            sha256_hash = data.get("sha256", "")
            changelog = data.get("changelog", "بروزرسانی جدید موجود است.")

            has_update = latest > CURRENT_VERSION
            return {
                "has_update": has_update,
                "current_version": CURRENT_VERSION,
                "latest_version": latest,
                "download_url": download_url,
                "sha256": sha256_hash,
                "changelog": changelog,
            }
    except Exception as exc:
        return {"has_update": False, "message": f"خطا در بررسی بروزرسانی: {exc}"}


def download_and_verify_update(download_url: str, expected_sha256: str, target_file: Path) -> bool:
    try:
        req = urllib.request.Request(download_url, headers={"User-Agent": "ElectroCalcMobile"})
        hasher = hashlib.sha256()
        with urllib.request.urlopen(req, timeout=30) as resp, open(target_file, "wb") as out_f:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out_f.write(chunk)
                hasher.update(chunk)

        if expected_sha256:
            calc_hash = hasher.hexdigest().lower()
            if calc_hash != expected_sha256.lower():
                target_file.unlink(missing_ok=True)
                raise ValueError("هش SHA-256 مطابقت ندارد.")
        return True
    except Exception as exc:
        target_file.unlink(missing_ok=True)
        raise RuntimeError(f"خطا در دانلود یا تایید بروزرسانی: {exc}")
