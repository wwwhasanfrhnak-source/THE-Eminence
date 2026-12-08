"""ثابت‌های ثابت برنامه - رنگ، فونت، ابعاد، عنوان‌ها."""

# ---------- اطلاعات برنامه ----------
APP_NAME = "TheEminence"
APP_TITLE = "THE Eminence — Professional Electrical Calculator"
APP_VERSION = "0.1.0"

# آدرس مانیفست به‌روزرسانی. می‌توان آن را با متغیر محیطی
# ELECTROCALC_UPDATE_URL یا کلید app_settings با نام update_manifest_url
# هم بازنویسی کرد. خالی بودن یعنی بررسی خودکار غیرفعال است.
UPDATE_MANIFEST_URL = ""
UPDATE_CHECK_INTERVAL_SECONDS = 6 * 60 * 60

# ---------- ابعاد پنجره ----------
WINDOW_WIDTH = 1000
WINDOW_HEIGHT = 680
WINDOW_MIN_WIDTH = 800
WINDOW_MIN_HEIGHT = 560

# ---------- رنگ‌ها (تم صنعتی) ----------
COLOR_BG = "#f4f6f8"          # پس‌زمینه کلی
COLOR_HEADER_BG = "#1f3a5f"   # نوار بالا (سرمه‌ای)
COLOR_HEADER_FG = "#ffffff"   # متن نوار بالا
COLOR_ACCENT = "#f5a623"      # رنگ تاکیدی (نارنجی)
COLOR_TAB_BG = "#ffffff"
COLOR_BORDER = "#d8dee6"
COLOR_TEXT = "#1f2937"
COLOR_MUTED = "#6b7280"
COLOR_DANGER = "#dc2626"
COLOR_SUCCESS = "#16a34a"

# ---------- فونت‌ها (استاندارد THE Eminence) ----------
# فارسی/RTL و اعداد متن: Vazirmatn
# برند و برچسب‌های انگلیسی: Inter
# مقادیر فنی، کد و ستون‌های عددی: JetBrains Mono
from electrocalc.ui.font_system import fa, mono

FONT_FAMILY = "Vazirmatn"
FONT_BRAND = "Inter"
FONT_MONO = "JetBrains Mono"
FONT_TITLE = fa(16, "bold")
FONT_HEADER = fa(12, "semibold")
FONT_BODY = fa(10, "regular")
FONT_SMALL = fa(9, "regular")
FONT_LABEL = fa(10, "semibold")
FONT_RESULT = mono(11, "semibold")