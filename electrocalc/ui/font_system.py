"""مرکز واحد تایپوگرافی THE Eminence.

سه نقش ثابت داریم:

* ``fa``   → Vazirmatn برای متن فارسی/RTL و اعداد داخل متن
* ``en``   → Inter برای برند، برچسب‌های انگلیسی و واحدها
* ``mono`` → Red Hat Mono برای مقادیر فنی، کد و ستون‌های عددی

وزن‌ها همیشه از یک واژه‌نامهٔ ثابت می‌آیند تا در همهٔ تب‌ها یکسان بمانند:
``regular`` (متن/توضیح)، ``medium``/``semibold`` (عنوان کارت، منو، دکمه)
و ``bold`` (تیتر اصلی و اعداد KPI).
"""

from __future__ import annotations

import ctypes
import os
from pathlib import Path
from typing import Iterable

from electrocalc.utils.paths import assets_dir

FONT_FA = "Vazirmatn"
FONT_EN = "Inter"
FONT_MONO = "Red Hat Mono"

# خانواده‌های وزن‌دار فایل‌های استاتیک؛ ویندوز این‌ها را به‌عنوان family جدا می‌شناسد.
FONT_FA_MEDIUM = "Vazirmatn Medium"
FONT_FA_SEMIBOLD = "Vazirmatn SemiBold"
FONT_EN_MEDIUM = "Inter Medium"
FONT_EN_SEMIBOLD = "Inter SemiBold"
FONT_MONO_MEDIUM = "Red Hat Mono Medium"
FONT_MONO_SEMIBOLD = "Red Hat Mono SemiBold"

ROLE_FAMILIES = {"fa": FONT_FA, "en": FONT_EN, "mono": FONT_MONO}

WEIGHTS = ("regular", "medium", "semibold", "bold")

_WEIGHT_ALIASES = {
    None: "regular",
    "": "regular",
    "normal": "regular",
    "regular": "regular",
    "book": "regular",
    "medium": "medium",
    "500": "medium",
    "semibold": "semibold",
    "semi-bold": "semibold",
    "semi_bold": "semibold",
    "demibold": "semibold",
    "600": "semibold",
    "bold": "bold",
    "700": "bold",
}

_WEIGHTED_FAMILIES = {
    (FONT_FA, "medium"): FONT_FA_MEDIUM,
    (FONT_FA, "semibold"): FONT_FA_SEMIBOLD,
    (FONT_EN, "medium"): FONT_EN_MEDIUM,
    (FONT_EN, "semibold"): FONT_EN_SEMIBOLD,
    (FONT_MONO, "medium"): FONT_MONO_MEDIUM,
    (FONT_MONO, "semibold"): FONT_MONO_SEMIBOLD,
}

# فایل‌های همراه برنامه؛ هر کدام که موجود باشد ثبت می‌شود.
_FONT_FILES = (
    "Vazirmatn-Regular.ttf",
    "Vazirmatn-Medium.ttf",
    "Vazirmatn-SemiBold.ttf",
    "Vazirmatn-Bold.ttf",
    "Inter-Regular.ttf",
    "Inter-Medium.ttf",
    "Inter-SemiBold.ttf",
    "Inter-Bold.ttf",
    "JetBrainsMono-Regular.ttf",
    "JetBrainsMono-Medium.ttf",
    "JetBrainsMono-SemiBold.ttf",
    "JetBrainsMono-Bold.ttf",
    "RedHatMono-Regular.ttf",
    "RedHatMono-Medium.ttf",
    "RedHatMono-SemiBold.ttf",
    "RedHatMono-Bold.ttf",
)

_FONT_READY = False
_FAMILIES: set[str] | None = None


def font_dir() -> Path:
    """پوشهٔ فونت‌های همراه برنامه."""
    return assets_dir() / "fonts"


def font_files() -> list[Path]:
    """فایل‌های فونت موجود در پوشهٔ assets."""
    base = font_dir()
    return [base / name for name in _FONT_FILES if (base / name).is_file()]


def register_bundled_fonts(force: bool = False) -> list[Path]:
    """همهٔ فونت‌های همراه را برای همین فرایند ثبت می‌کند.

    از ``AddFontResourceExW`` با پرچم FR_PRIVATE استفاده می‌کنیم تا نیازی به
    نصب فونت روی سیستم کاربر نباشد و برنامه پرتابل بماند. روی سیستم‌های غیر
    ویندوز فایل‌ها دست‌نخورده می‌مانند و Tk از فونت‌های سیستم استفاده می‌کند.
    """
    global _FONT_READY
    loaded = font_files()
    if _FONT_READY and not force:
        return loaded
    _FONT_READY = True
    if os.name != "nt":
        return loaded

    gdi32 = getattr(ctypes.windll, "gdi32", None)
    if gdi32 is None:
        return loaded
    for path in loaded:
        try:
            gdi32.AddFontResourceExW(str(path), 0x10, 0)  # FR_PRIVATE
        except (AttributeError, OSError):
            pass
    return loaded


def normalize_weight(weight) -> str:
    """وزن‌های رایج (normal/600/DemiBold و…) را به واژه‌نامهٔ ثابت تبدیل می‌کند."""
    if isinstance(weight, str):
        key = weight.strip().casefold()
    else:
        key = weight
    return _WEIGHT_ALIASES.get(key, "regular")


def available_families(root=None) -> set[str]:
    """فهرست خانواده‌های قابل‌استفاده در Tk (با cache)."""
    global _FAMILIES
    if _FAMILIES is not None:
        return _FAMILIES
    try:
        import tkinter.font as tkfont

        names = tkfont.families(root) if root is not None else tkfont.families()
        _FAMILIES = {str(name).casefold() for name in names}
    except Exception:
        _FAMILIES = set()
    return _FAMILIES


def refresh_families(root=None) -> set[str]:
    """بعد از ساخته‌شدن ریشهٔ Tk دوباره فهرست خانواده‌ها را می‌خواند."""
    global _FAMILIES
    _FAMILIES = None
    return available_families(root)


def _family_available(family: str) -> bool:
    families = available_families()
    # اگر هنوز هیچ ریشهٔ Tk ساخته نشده باشد، به ثبت GDI اعتماد می‌کنیم.
    return not families or family.casefold() in families


def family_for(role: str = "fa", weight: str = "regular") -> tuple[str, str]:
    """خانواده و وزن قابل‌استفاده در Tk را برمی‌گرداند.

    خروجی دوم فقط ``normal`` یا ``bold`` است، چون Tk وزن‌های میانی ندارد؛
    برای Medium/SemiBold از خانوادهٔ استاتیک وزن‌دار استفاده می‌شود.
    """
    base = ROLE_FAMILIES.get(role, role)
    weight = normalize_weight(weight)

    if weight == "bold":
        return base, "bold"
    if weight == "regular":
        return base, "normal"

    candidate = _WEIGHTED_FAMILIES.get((base, weight))
    if candidate and _family_available(candidate):
        return candidate, "normal"

    # اگر فایل وزن‌دار در دسترس نبود، افتادن به نزدیک‌ترین وزن امن.
    return base, "bold" if weight == "semibold" else "normal"


def font(role: str = "fa", size: int = 10, weight: str = "regular") -> tuple[str, int, str]:
    """یک tuple آماده برای ``tk.Label(font=...)`` و ttk."""
    family, tk_weight = family_for(role, weight)
    return family, int(size), tk_weight


# نام‌های کوتاه برای خوانایی در کد رابط کاربری.
def fa(size: int = 10, weight: str = "regular") -> tuple[str, int, str]:
    return font("fa", size, weight)


def en(size: int = 10, weight: str = "regular") -> tuple[str, int, str]:
    return font("en", size, weight)


def mono(size: int = 10, weight: str = "regular") -> tuple[str, int, str]:
    return font("mono", size, weight)


def ctk_font(role: str = "fa", size: int = 11, weight: str = "regular"):
    """فونت CustomTkinter با همان نقش و وزن مرکزی."""
    import customtkinter as ctk

    family, tk_weight = family_for(role, weight)
    return ctk.CTkFont(family=family, size=int(size), weight=tk_weight)


def apply_tk_defaults(root=None) -> None:
    """فونت پیش‌فرض همهٔ ویجت‌های Tk را روی نقش‌های مرکزی تنظیم می‌کند."""
    try:
        import tkinter.font as tkfont
    except Exception:
        return

    try:
        register_bundled_fonts()
    except Exception:
        pass
    if root is not None:
        try:
            refresh_families(root)
        except Exception:
            pass

    roles = {
        "TkDefaultFont": ("fa", 10, "regular"),
        "TkTextFont": ("fa", 10, "regular"),
        "TkMenuFont": ("fa", 10, "regular"),
        "TkHeadingFont": ("fa", 12, "semibold"),
        "TkCaptionFont": ("fa", 9, "regular"),
        "TkSmallCaptionFont": ("fa", 8, "regular"),
        "TkIconFont": ("fa", 10, "regular"),
        "TkTooltipFont": ("fa", 9, "regular"),
        "TkFixedFont": ("mono", 10, "regular"),
    }
    for name, (role, size, weight) in roles.items():
        try:
            family, tk_weight = family_for(role, weight)
            tkfont.nametofont(name, root=root).configure(
                family=family, size=size, weight=tk_weight)
        except Exception:
            continue


def describe() -> dict:
    """اطلاعات تایپوگرافی برای صفحهٔ سلامت/تنظیمات."""
    return {
        "fa": family_for("fa", "regular")[0],
        "en": family_for("en", "regular")[0],
        "mono": family_for("mono", "regular")[0],
        "files": [path.name for path in font_files()],
        "roles": dict(ROLE_FAMILIES),
        "weights": WEIGHTS,
    }
