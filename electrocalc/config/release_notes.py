"""تغییرات هر نسخه برنامه — برای نمایش «تازه‌ها» و یادداشت بسته آپدیت."""

RELEASE_NOTES = {
    "0.2.0": [
        "طراحی جدید روشن/تاریک با پالت یکپارچه و کنتراست بهتر",
        "فونت Red Hat Mono برای اعداد و کد",
        "دکمه ویرایش در تب‌های ساعات کار، مصالح، هزینه‌ها و فایل‌ها",
        "پین کردن تب‌ها در سایدبار (برای هر کاربر)",
        "حذف کاربر با وضعیت «حذف شده» — سوابق و آمار حفظ می‌شود",
        "خروجی حساب کاربری رمزنگاری‌شده برای انتقال از راه دور",
        "تبادل اطلاعات با فایل رمزشده (.ecdata) برای دستگاه‌های دور",
        "آپدیت برنامه از طریق همگام‌سازی LAN یا فایل",
        "نمایش نسخه برنامه در تب همگام‌سازی",
    ],
    "0.1.0": [
        "نسخه اولیه THE Eminence",
    ],
}


def notes_for(version):
    """فهرست تغییرات یک نسخه؛ اگر نبود، فهرست خالی."""
    return list(RELEASE_NOTES.get(str(version or "").lstrip("vV"), []))


def current_notes():
    from electrocalc.config import constants as C
    return notes_for(C.APP_VERSION)


def format_notes(version, notes=None):
    """متن آماده نمایش برای یک نسخه."""
    items = notes if notes is not None else notes_for(version)
    if not items:
        return f"نسخه {version} — بدون یادداشت."
    lines = [f"نسخه {version}:"]
    lines.extend(f"• {item}" for item in items)
    return "\n".join(lines)
