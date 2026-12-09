"""Optional, resumable auto-update with SHA-256 verification.

The updater never writes to the database, exports, backups, uploads, avatars,
or logs.  It only touches its own ``updates`` directory and, when the user
accepts an update, program files (or the executable) on the next restart.

Manifest schema (JSON):
    {
      "version": "0.2.0",
      "url": "https://example.com/THE-Eminence-0.2.0.zip",
      "sha256": "<64 hex chars>",
      "notes": "تغییرات این نسخه...",
      "asset_type": "zip" | "exe",   # optional if the URL has a suffix
      "size": 123456,                # optional
      "min_version": "0.1.0"         # optional, informational
    }

Set the manifest address through ``ELECTROCALC_UPDATE_URL``, the
``update_manifest_url`` app setting, or ``constants.UPDATE_MANIFEST_URL``.
"""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from electrocalc.config import constants as C
from electrocalc.utils.paths import app_dir, data_dir, ensure_dir, is_frozen

USER_AGENT = f"THE-Eminence-Updater/{C.APP_VERSION}"
MAX_MANIFEST_BYTES = 256 * 1024
MAX_DOWNLOAD_BYTES = 512 * 1024 * 1024
MAX_EXTRACTED_BYTES = 512 * 1024 * 1024
MAX_ZIP_ENTRIES = 20000
DOWNLOAD_TIMEOUT = 20
CHUNK_SIZE = 256 * 1024

_PROTECTED_DIRS = {
    "exports", "backups", "uploads", "media", "logs", "updates",
    "rollback", "avatars", ".git", ".venv", "venv", "node_modules",
}
_SKIP_DIRS = {"__pycache__", ".git", ".venv", "venv", "node_modules"}
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class UpdateError(Exception):
    """خطای قابل نمایش به کاربر در فرایند به‌روزرسانی."""


class UpdateCancelled(UpdateError):
    """کاربر دانلود را لغو کرد؛ فایل ناقص برای ادامه نگه داشته می‌شود."""


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_version(version):
    text = _SAFE_NAME_RE.sub("_", str(version or "")).strip("._")
    return text[:48] or "update"


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _version_key(version):
    parts = re.findall(r"\d+", str(version or ""))
    if not parts:
        return (0,)
    return tuple(int(part) for part in parts[:4])


def _is_newer(remote_version, current_version):
    return _version_key(remote_version) > _version_key(current_version)


def _write_json_atomic(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            value = json.load(handle)
        return value if isinstance(value, dict) else None
    except (OSError, ValueError, TypeError):
        return None


def _is_within(path, root):
    try:
        candidate = Path(path).resolve()
        base = Path(root).resolve()
        return os.path.commonpath([str(candidate), str(base)]) == str(base)
    except (OSError, ValueError):
        return False


def get_manifest_url():
    """ترتیب اولویت: متغیر محیطی، تنظیم برنامه، ثابت‌های برنامه."""
    value = (os.environ.get("ELECTROCALC_UPDATE_URL") or "").strip()
    if value:
        return value
    try:
        from electrocalc.core import settings as settings_module
        value = str(
            settings_module.get_setting("update_manifest_url", "") or ""
        ).strip()
        if value:
            return value
    except Exception:
        pass
    value = str(getattr(C, "UPDATE_MANIFEST_URL", "") or "").strip()
    return value or None


def _read_manifest(url, timeout=10):
    request = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Cache-Control": "no-cache",
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            data = response.read(MAX_MANIFEST_BYTES + 1)
            final_url = response.geturl()
    except HTTPError as exc:
        raise UpdateError(f"مانیفست به‌روزرسانی در دسترس نیست (HTTP {exc.code}).") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise UpdateError(f"دریافت مانیفست به‌روزرسانی ناموفق بود: {exc}") from exc
    if len(data) > MAX_MANIFEST_BYTES:
        raise UpdateError("فایل مانیفست بیش از اندازه مجاز است.")
    try:
        payload = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateError("مانیفست به‌روزرسانی JSON معتبر نیست.") from exc
    if not isinstance(payload, dict):
        raise UpdateError("ساختار مانیفست به‌روزرسانی معتبر نیست.")
    return payload, final_url


def _manifest_asset_type(manifest, url):
    value = str(
        manifest.get("asset_type")
        or manifest.get("kind")
        or manifest.get("type")
        or ""
    ).strip().lower()
    if value in ("zip", "exe"):
        return value
    path = urlparse(url).path.lower()
    if path.endswith(".zip"):
        return "zip"
    if path.endswith(".exe"):
        return "exe"
    raise UpdateError("نوع بسته به‌روزرسانی (zip یا exe) مشخص نیست.")


def _normalize_manifest(manifest, manifest_url):
    version = str(manifest.get("version") or "").strip()
    version = version[1:] if version[:1] in ("v", "V") else version
    if not version:
        raise UpdateError("نسخه در مانیفست مشخص نشده است.")

    urls = manifest.get("urls")
    candidates = []
    if isinstance(urls, list):
        candidates.extend(str(item) for item in urls if item)
    if manifest.get("url"):
        candidates.insert(0, str(manifest["url"]))
    if not candidates:
        raise UpdateError("آدرس دانلود در مانیفست مشخص نشده است.")

    selected_url = None
    for item in candidates:
        resolved = urljoin(manifest_url, item)
        if urlparse(resolved).scheme.lower() in ("http", "https"):
            selected_url = resolved
            break
    if not selected_url:
        raise UpdateError("آدرس دانلود مانیفست معتبر نیست.")

    checksum = str(manifest.get("sha256") or "").strip().lower()
    if checksum.startswith("sha256:"):
        checksum = checksum.split(":", 1)[1]
    if not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise UpdateError("SHA-256 در مانیفست معتبر نیست؛ به‌روزرسانی رد شد.")

    size = manifest.get("size")
    try:
        size = int(size) if size is not None else None
    except (TypeError, ValueError):
        size = None
    if size is not None and (size <= 0 or size > MAX_DOWNLOAD_BYTES):
        raise UpdateError("اندازه فایل به‌روزرسانی معتبر نیست.")

    asset_type = _manifest_asset_type(manifest, selected_url)
    return {
        "version": version,
        "url": selected_url,
        "sha256": checksum,
        "notes": str(manifest.get("notes") or "").strip(),
        "asset_type": asset_type,
        "size": size,
        "min_version": str(manifest.get("min_version") or "").strip(),
        "manifest_url": manifest_url,
    }


def check_for_update(manifest_url=None, timeout=10):
    """اگر نسخه جدیدتری موجود باشد اطلاعات آن را برمی‌گرداند، وگرنه None."""
    url = (manifest_url or get_manifest_url() or "").strip()
    if not url:
        return None
    if urlparse(url).scheme.lower() not in ("http", "https"):
        raise UpdateError("آدرس مانیفست باید http یا https باشد.")
    manifest, final_url = _read_manifest(url, timeout=timeout)
    info = _normalize_manifest(manifest, final_url)
    if not _is_newer(info["version"], C.APP_VERSION):
        return None
    info["current_version"] = C.APP_VERSION
    return info


def _safe_filename(url, asset_type):
    name = Path(urlparse(url).path).name
    name = _SAFE_NAME_RE.sub("_", name).strip("._")
    if not name:
        name = "update"
    if len(name) > 100:
        name = name[:100]
    suffix = Path(name).suffix.lower()
    if suffix not in (".zip", ".exe"):
        name += ".zip" if asset_type == "zip" else ".exe"
    return name


def _download_file(info, download_dir, progress_cb=None, cancel_event=None,
                   allow_restart=True):
    expected = info["sha256"]
    asset_type = info["asset_type"]
    filename = _safe_filename(info["url"], asset_type)
    download_dir = ensure_dir(download_dir)
    final_path = download_dir / filename
    part_path = final_path.with_name(final_path.name + ".part")
    expected_size = info.get("size")

    def progress(percent, text):
        if progress_cb is not None:
            try:
                progress_cb(percent, text)
            except Exception:
                pass

    if final_path.exists():
        try:
            if _sha256_file(final_path) == expected:
                progress(100, "فایل به‌روزرسانی از قبل دانلود شده است.")
                return final_path
        except OSError:
            pass
        try:
            final_path.unlink()
        except OSError as exc:
            raise UpdateError(f"حذف فایل قدیمی ناموفق بود: {exc}") from exc

    if part_path.exists():
        try:
            part_size = part_path.stat().st_size
        except OSError:
            part_size = 0
        if expected_size and part_size == expected_size:
            if _sha256_file(part_path) == expected:
                os.replace(part_path, final_path)
                progress(100, "فایل به‌روزرسانی از قبل دانلود شده است.")
                return final_path
            part_path.unlink(missing_ok=True)
        elif expected_size and part_size > expected_size:
            part_path.unlink(missing_ok=True)

    existing = part_path.stat().st_size if part_path.exists() else 0
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/octet-stream",
    }
    if existing > 0:
        headers["Range"] = f"bytes={existing}-"

    request = Request(info["url"], headers=headers)
    try:
        response = urlopen(request, timeout=DOWNLOAD_TIMEOUT)
    except HTTPError as exc:
        if exc.code == 416 and existing > 0 and allow_restart:
            try:
                part_path.unlink(missing_ok=True)
            except OSError:
                pass
            return _download_file(
                info, download_dir, progress_cb, cancel_event,
                allow_restart=False,
            )
        raise UpdateError(f"دانلود به‌روزرسانی ناموفق بود (HTTP {exc.code}).") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise UpdateError(f"ارتباط برای دانلود برقرار نشد: {exc}") from exc

    try:
        status = getattr(response, "status", response.getcode())
        content_range = response.headers.get("Content-Range", "")
        total = None
        range_match = re.match(r"bytes\s+\d+-\d+/(\d+)", content_range)
        if range_match:
            total = int(range_match.group(1))
        elif response.headers.get("Content-Length"):
            try:
                length = int(response.headers["Content-Length"])
                total = existing + length if status == 206 else length
            except ValueError:
                total = expected_size
        else:
            total = expected_size

        if status == 206 and existing > 0:
            mode = "ab"
            downloaded = existing
        else:
            mode = "wb"
            existing = 0
            downloaded = 0

        if total and total > MAX_DOWNLOAD_BYTES:
            raise UpdateError("فایل به‌روزرسانی بیش از حد مجاز است.")

        progress(
            int(downloaded * 100 / total) if total else None,
            "در حال دانلود به‌روزرسانی…",
        )
        with open(part_path, mode) as handle:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise UpdateCancelled("دانلود به‌روزرسانی لغو شد.")
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                handle.write(chunk)
                downloaded += len(chunk)
                if downloaded > MAX_DOWNLOAD_BYTES:
                    raise UpdateError("حجم دانلود از حد مجاز بیشتر شد.")
                percent = int(downloaded * 100 / total) if total else None
                text = (
                    f"دانلود {downloaded / (1024 * 1024):.1f} مگابایت"
                    + (f" از {total / (1024 * 1024):.1f}" if total else "")
                )
                progress(percent, text)
    finally:
        try:
            response.close()
        except Exception:
            pass

    if cancel_event is not None and cancel_event.is_set():
        raise UpdateCancelled("دانلود به‌روزرسانی لغو شد.")
    if total and downloaded < total:
        raise UpdateError("دانلود کامل نشد؛ دوباره تلاش کنید (ادامه از همان فایل).")

    progress(100, "دانلود کامل شد؛ بررسی SHA-256…")
    try:
        actual = _sha256_file(part_path)
    except OSError as exc:
        raise UpdateError(f"خواندن فایل دانلودشده ناموفق بود: {exc}") from exc
    if actual != expected:
        try:
            part_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise UpdateError("SHA-256 فایل دانلودشده مطابق مانیفست نیست؛ فایل حذف شد.")

    try:
        os.replace(part_path, final_path)
    except OSError as exc:
        raise UpdateError(f"ثبت فایل نهایی به‌روزرسانی ناموفق بود: {exc}") from exc
    return final_path


def _safe_zip_parts(name):
    raw = str(name).replace("\\", "/")
    if "\x00" in raw:
        return None
    if re.match(r"^[A-Za-z]:", raw):
        return None
    pure = PurePosixPath(raw)
    if pure.is_absolute() or ".." in pure.parts:
        return None
    parts = tuple(part for part in pure.parts if part not in ("", "."))
    return parts or None


def _is_protected_file(parts):
    lowered = [part.lower() for part in parts]
    if any(part in _PROTECTED_DIRS for part in lowered[:-1]):
        return True
    name = lowered[-1]
    if name.endswith((".db", ".sqlite", ".sqlite3", ".db-wal", ".db-shm")):
        return True
    if name in (".env", "pending_update.json", "last_applied.json"):
        return True
    return False


def _strip_single_wrapper(paths):
    if not paths:
        return paths
    firsts = {path[0] for path in paths if path}
    if len(firsts) != 1 or not all(len(path) > 1 for path in paths):
        return paths
    stripped = [tuple(path[1:]) for path in paths]
    if any(
        parts and parts[0].lower() in ("main.py", "electrocalc")
        for parts in stripped
    ):
        return stripped
    return paths


def _extract_zip(archive, staging_dir, cancel_event=None):
    try:
        with zipfile.ZipFile(archive) as bundle:
            entries = []
            for info in bundle.infolist():
                if info.is_dir():
                    continue
                parts = _safe_zip_parts(info.filename)
                if parts is None:
                    raise UpdateError("بسته به‌روزرسانی شامل مسیر ناامن است.")
                mode = (info.external_attr >> 16) & 0o170000
                if mode == stat.S_IFLNK:
                    raise UpdateError("بسته به‌روزرسانی شامل پیوند نمادین است.")
                if any(part in _SKIP_DIRS for part in parts):
                    continue
                if parts[-1].lower().endswith(".pyc"):
                    continue
                entries.append((parts, info))
    except zipfile.BadZipFile as exc:
        raise UpdateError("فایل ZIP به‌روزرسانی معتبر نیست.") from exc
    except OSError as exc:
        raise UpdateError(f"باز کردن بسته به‌روزرسانی ناموفق بود: {exc}") from exc

    entries = [(parts, info) for parts, info in entries if parts]
    if not entries:
        raise UpdateError("بسته به‌روزرسانی خالی است.")
    if len(entries) > MAX_ZIP_ENTRIES:
        raise UpdateError("تعداد فایل‌های بسته بیش از حد مجاز است.")

    all_parts = [parts for parts, _ in entries]
    stripped = _strip_single_wrapper(all_parts)
    if len(stripped) == len(entries) and stripped != all_parts:
        entries = list(zip(stripped, [info for _, info in entries]))

    deduped = {}
    for parts, info in entries:
        deduped["/".join(parts)] = (parts, info)
    entries = list(deduped.values())

    total_size = 0
    for parts, info in entries:
        if _is_protected_file(parts):
            raise UpdateError(
                "بسته به‌روزرسانی شامل فایل‌های کاربر یا دیتابیس است و رد شد."
            )
        total_size += info.file_size
        if info.file_size > MAX_DOWNLOAD_BYTES:
            raise UpdateError("یکی از فایل‌های بسته بیش از حد مجاز است.")
    if total_size > MAX_EXTRACTED_BYTES:
        raise UpdateError("حجم بازشده بسته بیش از حد مجاز است.")

    staging_dir = ensure_dir(staging_dir)
    extracted = []
    try:
        with zipfile.ZipFile(archive) as bundle:
            for parts, info in entries:
                if cancel_event is not None and cancel_event.is_set():
                    raise UpdateCancelled("استخراج به‌روزرسانی لغو شد.")
                relative = "/".join(parts)
                destination = staging_dir.joinpath(*parts)
                if not _is_within(destination, staging_dir):
                    raise UpdateError("مسیر استخراج خارج از پوشه مجاز است.")
                destination.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(info) as source, open(destination, "wb") as target:
                    while True:
                        if cancel_event is not None and cancel_event.is_set():
                            raise UpdateCancelled("استخراج به‌روزرسانی لغو شد.")
                        chunk = source.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        target.write(chunk)
                extracted.append(relative)
    except UpdateCancelled:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise
    except (OSError, zipfile.BadZipFile) as exc:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise UpdateError(f"استخراج بسته به‌روزرسانی ناموفق بود: {exc}") from exc
    except Exception:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise
    return sorted(extracted)


def _pending_path():
    return ensure_dir(data_dir() / "updates") / "pending_update.json"


def _read_pending():
    return _read_json(_pending_path())


def _remove_pending():
    try:
        _pending_path().unlink(missing_ok=True)
    except OSError:
        pass


def _pending_ready(pending, updates_root):
    if not isinstance(pending, dict):
        return False
    mode = pending.get("mode")
    staged = pending.get("staged_dir")
    if not staged or not _is_within(staged, updates_root):
        return False
    staged_path = Path(staged)
    if mode == "source":
        files = pending.get("files")
        if not isinstance(files, list) or not files:
            return False
        for relative in files:
            if not isinstance(relative, str) or not relative:
                return False
            parts = _safe_zip_parts(relative)
            if parts is None or _is_protected_file(parts):
                return False
            if not (staged_path.joinpath(*parts)).is_file():
                return False
        return True
    if mode == "exe":
        exe_path = pending.get("exe_path")
        return bool(exe_path) and _is_within(exe_path, updates_root) and Path(exe_path).is_file()
    return False


def has_pending_update():
    pending = _read_pending()
    if not pending:
        return False
    return _pending_ready(pending, data_dir() / "updates")


def prepare_update(info, progress_cb=None, cancel_event=None):
    """دانلود + بررسی + آماده‌سازی؛ نوشتن pending برای اجرای بعدی."""
    if not isinstance(info, dict):
        raise UpdateError("اطلاعات به‌روزرسانی معتبر نیست.")
    version = str(info.get("version") or "").strip()
    url = str(info.get("url") or "").strip()
    checksum = str(info.get("sha256") or "").strip().lower()
    if not version or not url or not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise UpdateError("اطلاعات به‌روزرسانی ناقص است.")
    if urlparse(url).scheme.lower() not in ("http", "https"):
        raise UpdateError("آدرس دانلود باید http یا https باشد.")

    asset_type = str(info.get("asset_type") or "").strip().lower()
    if asset_type not in ("zip", "exe"):
        asset_type = _manifest_asset_type(info, url)
    info = dict(info)
    info["asset_type"] = asset_type
    info["sha256"] = checksum

    if asset_type == "exe" and not is_frozen():
        raise UpdateError("این بسته فقط برای نسخه اجرایی (EXE) قابل استفاده است.")

    updates_root = ensure_dir(data_dir() / "updates")
    pending_path = updates_root / "pending_update.json"
    existing = _read_json(pending_path)
    if (
        existing
        and existing.get("version") == version
        and existing.get("sha256") == checksum
        and _pending_ready(existing, updates_root)
    ):
        if progress_cb is not None:
            try:
                progress_cb(100, "به‌روزرسانی از قبل آماده اعمال است.")
            except Exception:
                pass
        return existing

    safe_version = _safe_version(version)
    download_dir = ensure_dir(updates_root / "downloads" / safe_version)
    archive = _download_file(
        info, download_dir, progress_cb=progress_cb, cancel_event=cancel_event,
    )
    if cancel_event is not None and cancel_event.is_set():
        raise UpdateCancelled("آماده‌سازی به‌روزرسانی لغو شد.")

    staging_root = ensure_dir(updates_root / "staging")
    staging_dir = staging_root / safe_version
    shutil.rmtree(staging_dir, ignore_errors=True)
    ensure_dir(staging_dir)

    pending = None
    try:
        if asset_type == "zip":
            files = _extract_zip(archive, staging_dir, cancel_event)
            if not files:
                raise UpdateError("بسته به‌روزرسانی هیچ فایلی ندارد.")
            if is_frozen():
                exe_files = [
                    item for item in files
                    if item.lower().endswith(".exe") and "/" not in item
                ]
                if len(exe_files) != 1:
                    raise UpdateError(
                        "برای نسخه اجرایی، بسته باید دقیقاً یک فایل EXE در ریشه داشته باشد."
                    )
                exe_path = staging_dir / exe_files[0]
                pending = {
                    "version": version,
                    "sha256": checksum,
                    "mode": "exe",
                    "staged_dir": str(staging_dir),
                    "files": [],
                    "exe_path": str(exe_path),
                    "asset_name": exe_files[0],
                    "notes": str(info.get("notes") or ""),
                    "created_at": _utc_now(),
                }
            else:
                pending = {
                    "version": version,
                    "sha256": checksum,
                    "mode": "source",
                    "staged_dir": str(staging_dir),
                    "files": files,
                    "exe_path": None,
                    "asset_name": None,
                    "notes": str(info.get("notes") or ""),
                    "created_at": _utc_now(),
                }
        else:
            if not is_frozen():
                raise UpdateError("بسته EXE برای نسخه سورس قابل اعمال نیست.")
            asset_name = _safe_filename(url, "exe")
            exe_path = staging_dir / asset_name
            shutil.copy2(archive, exe_path)
            pending = {
                "version": version,
                "sha256": checksum,
                "mode": "exe",
                "staged_dir": str(staging_dir),
                "files": [],
                "exe_path": str(exe_path),
                "asset_name": asset_name,
                "notes": str(info.get("notes") or ""),
                "created_at": _utc_now(),
            }

        _write_json_atomic(pending_path, pending)
    except UpdateCancelled:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise
    except Exception:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise

    if progress_cb is not None:
        try:
            progress_cb(100, "به‌روزرسانی آماده است؛ در اجرای بعدی اعمال می‌شود.")
        except Exception:
            pass
    return pending


def _apply_source_update(pending, updates_root):
    target_root = app_dir()
    staged = Path(pending["staged_dir"])
    files = pending.get("files") or []
    backup_root = ensure_dir(
        updates_root / "rollback" / _safe_version(pending.get("version"))
    )

    applied = []
    try:
        for relative in files:
            parts = _safe_zip_parts(relative)
            if parts is None or _is_protected_file(parts):
                raise UpdateError("مسیر فایل به‌روزرسانی معتبر نیست.")
            source = staged.joinpath(*parts)
            destination = target_root.joinpath(*parts)
            if not source.is_file():
                raise UpdateError(f"فایل آماده‌شده پیدا نشد: {relative}")
            if not _is_within(destination, target_root):
                raise UpdateError("مسیر مقصد به‌روزرسانی معتبر نیست.")
            destination.parent.mkdir(parents=True, exist_ok=True)
            backup = None
            if destination.exists():
                backup = backup_root.joinpath(*parts)
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destination, backup)
            applied.append((destination, backup))
            shutil.copy2(source, destination)
    except Exception as exc:
        for destination, backup in reversed(applied):
            try:
                if backup is not None and backup.exists():
                    shutil.copy2(backup, destination)
                elif destination.exists():
                    destination.unlink()
            except OSError:
                pass
        raise UpdateError(
            f"اعمال به‌روزرسانی ناموفق بود و نسخه قبلی بازگردانده شد: {exc}"
        ) from exc

    _write_json_atomic(
        updates_root / "last_applied.json",
        {
            "version": pending.get("version"),
            "mode": "source",
            "backup_dir": str(backup_root),
            "files": files,
            "applied_at": _utc_now(),
        },
    )
    return {
        "applied": True,
        "version": pending.get("version"),
        "restart_required": True,
    }


def _apply_exe_update(pending, updates_root):
    if not is_frozen():
        raise UpdateError("جایگزینی EXE فقط در نسخه اجرایی ممکن است.")
    if not _pending_ready(pending, updates_root):
        raise UpdateError("فایل EXE آماده‌شده معتبر نیست.")

    target = Path(sys.executable)
    staged_exe = Path(pending["exe_path"])
    if not target.exists() or target.resolve() == staged_exe.resolve():
        raise UpdateError("مسیر فایل اجرایی برای به‌روزرسانی معتبر نیست.")

    backup_root = ensure_dir(
        updates_root / "rollback" / _safe_version(pending.get("version"))
    )
    backup_exe = backup_root / target.name
    old_path = target.with_name(target.name + ".old")
    try:
        shutil.copy2(target, backup_exe)
    except OSError as exc:
        raise UpdateError(f"ساخت نسخه پشتیبان EXE ناموفق بود: {exc}") from exc

    try:
        if old_path.exists():
            old_path.unlink()
        os.replace(target, old_path)
        shutil.copy2(staged_exe, target)
        if _sha256_file(target) != pending.get("sha256"):
            raise UpdateError("SHA-256 فایل EXE پس از کپی مطابقت ندارد.")
    except Exception as exc:
        try:
            if target.exists():
                target.unlink()
            if old_path.exists():
                os.replace(old_path, target)
        except OSError:
            pass
        raise UpdateError(f"جایگزینی EXE ناموفق بود: {exc}") from exc

    _write_json_atomic(
        updates_root / "last_applied.json",
        {
            "version": pending.get("version"),
            "mode": "exe",
            "backup_exe": str(backup_exe),
            "applied_at": _utc_now(),
        },
    )
    _remove_pending()

    try:
        creationflags = getattr(subprocess, "DETACHED_PROCESS", 0)
        subprocess.Popen(
            [str(target), *sys.argv[1:]],
            cwd=str(target.parent),
            close_fds=True,
            creationflags=creationflags,
        )
    except Exception as exc:
        try:
            target.unlink(missing_ok=True)
            if old_path.exists():
                os.replace(old_path, target)
            _write_json_atomic(updates_root / "pending_update.json", pending)
        except OSError:
            pass
        raise UpdateError(f"اجرای نسخه جدید ناموفق بود: {exc}") from exc

    os._exit(0)


def build_update_package(dest_dir=None):
    """ساخت بسته به‌روزرسانی (EXE + manifest) برای ارسال به دستگاه دیگر."""
    if not is_frozen():
        raise UpdateError(
            "بسته به‌روزرسانی فقط در نسخه اجرایی (EXE) ساخته می‌شود."
        )
    version = str(C.APP_VERSION)
    exe_path = Path(sys.executable)
    if not exe_path.exists():
        raise UpdateError("فایل اجرایی پیدا نشد.")
    checksum = _sha256_file(exe_path)
    from electrocalc.config import release_notes
    notes = release_notes.current_notes()
    manifest = {
        "version": version,
        "sha256": checksum,
        "asset_type": "exe",
        "notes": "\n".join(notes) if notes else "",
        "created_at": _utc_now(),
    }
    dest_dir = ensure_dir(
        dest_dir or (data_dir() / "updates" / "packages")
    )
    out = Path(dest_dir) / f"ElectroCalc-update-{_safe_version(version)}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(exe_path, "ElectroCalc.exe")
        zf.writestr(
            "manifest.json",
            json.dumps(manifest, ensure_ascii=False, indent=2),
        )
    return str(out)


def stage_update_package(archive_path):
    """اعتبارسنجی و آماده‌سازی بسته دریافتی از همتا یا فایل برای اجرای بعدی."""
    if not is_frozen():
        raise UpdateError("اعمال بسته EXE فقط در نسخه اجرایی ممکن است.")
    src = Path(archive_path)
    if not src.exists():
        raise ValueError("فایل به‌روزرسانی پیدا نشد.")
    try:
        with zipfile.ZipFile(src) as zf:
            names = [n for n in zf.namelist() if not n.endswith("/")]
            if "manifest.json" not in names:
                raise UpdateError("بسته به‌روزرسانی فاقد manifest است.")
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            if not isinstance(manifest, dict):
                raise UpdateError("مانیفست بسته به‌روزرسانی معتبر نیست.")
            exe_names = [n for n in names if n.lower().endswith(".exe")]
            if len(exe_names) != 1:
                raise UpdateError(
                    "بسته به‌روزرسانی باید دقیقاً یک فایل EXE داشته باشد."
                )
            parts = _safe_zip_parts(exe_names[0])
            if parts is None or len(parts) != 1:
                raise UpdateError("مسیر EXE داخل بسته نامعتبر است.")
            exe_bytes = zf.read(exe_names[0])
    except zipfile.BadZipFile as exc:
        raise UpdateError("فایل به‌روزرسانی ZIP معتبر نیست.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateError("مانیفست بسته به‌روزرسانی معتبر نیست.") from exc

    version = str(manifest.get("version") or "").strip()
    version = version[1:] if version[:1] in ("v", "V") else version
    checksum = str(manifest.get("sha256") or "").strip().lower()
    if not version or not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise UpdateError("مانیفست بسته به‌روزرسانی ناقص است.")
    if not _is_newer(version, C.APP_VERSION):
        raise UpdateError(
            f"نسخه بسته ({version}) جدیدتر از نسخه فعلی نیست."
        )
    if hashlib.sha256(exe_bytes).hexdigest() != checksum:
        raise UpdateError("SHA-256 فایل EXE با مانیفست مطابقت ندارد.")

    updates_root = ensure_dir(data_dir() / "updates")
    safe_version = _safe_version(version)
    staging_dir = ensure_dir(updates_root / "staging" / safe_version)
    shutil.rmtree(staging_dir, ignore_errors=True)
    ensure_dir(staging_dir)
    exe_path = staging_dir / "ElectroCalc.exe"
    exe_path.write_bytes(exe_bytes)
    pending = {
        "version": version,
        "sha256": checksum,
        "mode": "exe",
        "staged_dir": str(staging_dir),
        "files": [],
        "exe_path": str(exe_path),
        "asset_name": "ElectroCalc.exe",
        "notes": str(manifest.get("notes") or ""),
        "created_at": _utc_now(),
    }
    _write_json_atomic(updates_root / "pending_update.json", pending)
    return pending


def apply_pending_update():
    """اعمال امن به‌روزرسانی آماده‌شده؛ فقط یک‌بار در شروع برنامه."""
    pending = _read_pending()
    if not pending:
        return None
    updates_root = ensure_dir(data_dir() / "updates")
    if not str(pending.get("version") or "").strip():
        _remove_pending()
        return None
    if not _is_newer(pending.get("version"), C.APP_VERSION):
        _remove_pending()
        return None
    if not _pending_ready(pending, updates_root):
        _remove_pending()
        raise UpdateError("فایل‌های به‌روزرسانی آماده ناقص بودند؛ دوباره دانلود کنید.")

    mode = pending.get("mode")
    if mode == "source":
        if is_frozen():
            raise UpdateError("بسته سورس برای نسخه اجرایی قابل اعمال نیست.")
        result = _apply_source_update(pending, updates_root)
        _remove_pending()
        return result
    if mode == "exe":
        _apply_exe_update(pending, updates_root)
        return None
    _remove_pending()
    raise UpdateError("حالت به‌روزرسانی ناشناخته است.")
