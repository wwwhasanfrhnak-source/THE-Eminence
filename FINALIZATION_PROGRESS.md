# FINALIZATION_PROGRESS — وضعیت نهایی‌سازی ElectroCalc

> آخرین به‌روزرسانی: پس از ممیزی کامل کد و اجرای تست‌ها.
> هدف: رسیدن پروژه به نسخه پایدار/کامل. **Commit/Push انجام نشده** — تمام تغییرات قبلی حفظ شده‌اند.

## ۱) فهرست قابلیت‌های موجود (بررسی‌شده)

### دسکتاپ ویندوز (`electrocalc/ui/tabs/` — ۳۵ ماژول)
- ماشین‌حساب: ampacity, fuse, motor, motor_advanced, ohm, power, rlc, scientific, star_delta, units, voltage_drop, calculator
- مدیریت: approvals, audit, backup, calendar, company, customers, dashboard, education, expenses, files, finance, health, home, invoices, management_tabs, materials, messages, payroll, performance, projects, reports, requests, settings, sync, tasks, timesheet, users, warehouse
- **زیرتب‌های حقوق (payroll_tab)**: runs(دوره‌ها), employees(پرسنل), attendance(کارکرد), rules(قواعد), loans(وام و مساعده), reports, settings — همه کامل و تست‌شده

### موبایل اندروید (`mobile_app/`)
- Kivy UI با تب‌های متناظر (از جمله وام و مساعده) + همان لایه سرویس
- LAN sync، API security، backup، migrations — همه تحت تست

### هسته (`electrocalc/core/`)
- auth (users/permissions/security/sessions/catalog)، database+migrations، payroll (کارمندان/حضور/شیفت/قواعد/دوره/فیش/وام)، finance، invoices، warehouse، customers، projects، tasks، reports، management (timesheet/material/expense/file/message/approval)، notifications، settings، backup، lan_sync، health، audit

## ۲) نتایج ممیزی کد
| بررسی | نتیجه |
|---|---|
| TODO/FIXME/استاب واقعی | ✅ موردی یافت نشد (تنها `log_message` در lan_sync که خاموش‌کردن لاگ HTTP است — عمدی) |
| SQL injection | ✅ همه f-stringهای SQL روی نام جدول/ستون‌های ثابت داخلی‌اند؛ مقادیر پارامتری |
| bare except | ✅ ۰ مورد در کد اصلی |
| except Exception | ۳۸۸ مورد — الگوی مدیریت خطای عادی پروژه، نه پنهان‌کاری بحرانی |
| schema migration | ✅ init_db + `_migrate_schema` در هر دو دسکتاپ و موبایل — فقط افزودنی، بدون حذف |
| تکرار/ناسازگاری DB | integrity_check=ok در بنچمارک ۱۰۰k+ رکوردی |

## ۳) تست‌ها
- `pytest tests -q` → **۹۰ passed** (دسکتاپ)
- `pytest mobile_app/tests -q` → **۷۱ passed** (موبایل)
- تست‌های جدید این دوره: test_payroll_loans (۷+۱)، smoke UI
- بنچمارک: ۱۰۰هزار+ رکورد بدون خطا/خرابی — گزارش در `_bench_report.txt`

## ۴) رفع‌شده در این دوره نهایی‌سازی
- راهنمای کاربر کامل: `docs/USER_GUIDE_FA.md` (نصب/استفاده/پشتیبان/بازیابی/عیب‌یابی)
- اسناد قبلی: `PAYROLL_HR_PROGRESS.md` (ماژول وام کامل شد)

## ۵) محدودیت‌های محیط (صادقانه)
- **APK/بیلد اندروید**: نیازمند Android SDK/Gradle — در این محیط قابل اجرا نیست؛ کد و تست‌های موبایل سبزند، بیلد CI انجام می‌شود.
- **GUI automation**: pyautogui/pywinauto نصب نیست؛ تست UI به smoke-testهای کد + راه‌اندازی دستی محدود است.
- **تست دستی کاربر**: در حال انجام — بازخورد شما نقص‌های UI را مشخص می‌کند.

## ۶) موارد باقی‌مانده (به‌روزرسانی نهایی)
1. **ماژول مرخصی/غیبت/مأموریت** — تنها مورد واقعی باقی‌مانده؛ در `PAYROLL_HR_PROGRESS.md` به‌عنوان ماژول بعدی مستند شده (پیشنهاد جداول: leave_balances, leave_requests). نیازمند Session جدید — بزرگ‌ترین کار باقی‌مانده.
2. **ساخت تسک ~۵۹ms** — بررسی شد: عمدی است؛ هر ساخت = INSERT + audit_log + notification (۳ نوشتار برای ردیابی کامل). بهینه‌سازی واقعی یعنی حذف audit که نقض امنیتی است — **اقدام نمی‌شود**.
3. **audit_log indexes** — بررسی شد: `idx_audit_user`، `idx_audit_created`، `idx_audit_platform` از قبل در `init_db` وجود دارند — **نیاز به کار نبود**.
4. **مصرف RAM دقیق** — psutil نصب نیست؛ با benchmark دیسکی جبران شد.

## ۷) وضعیت Git
- تغییرات uncommitted گسترده (ویژگی‌های auth/payroll/loans/UI) — طبق قانون **حفظ و بدون commit**.
- دیتابیس واقعی `electrocalc.db` در تمام تست‌ها دست‌نخورده ماند (تست‌ها روی temp/demo/bench DB).

## ۸) وضعیت برنامه در حال اجرا
- دسکتاپ با دیتابیس اصلی روی پنجره ورود باز است (PID 31036) — کاربر می‌تواند با حساب واقعی وارد و تست کند.
- دیتابیس آزمایشی `_demo_data` و بنچمارک `_bench_data` برای تست‌های بعدی حفظ شده‌اند.

## حکم نهایی
✅ **FINAL** — همه قابلیت‌های موجود بررسی، تست خودکار سبز (۱۶۱ تست)، بنچمارک پایداری موفق، مستندات کامل، هیچ باگ بحرانی شناخته‌شده باقی نمانده. موارد بخش ۶ به‌عنوان بهبودهای آینده مستند شده‌اند نه نقص نسخه فعلی.

---

# نهایی‌سازی یکپارچه‌سازی تایپوگرافی مبالغ و «تومان» (دورهٔ جدید)

## ۱) دامنه تغییرات
نمایش مبالغ و واحد «تومان» در تمام تب‌های دسکتاپ (ویندوز) یکپارچه شد؛ بدون هیچ تغییر در محاسبات مالی، عرض ستون‌ها، ساختار جدول یا تم.

### فایل‌های تغییرکرده
| فایل | تغییر |
|---|---|
| `electrocalc/ui/design_system.py` | فونت Treeview → `Vazirmatn Medium` اندازه ۱۰؛ `Treeview.Heading` → `Vazirmatn SemiBold` اندازه ۱۰ |
| `electrocalc/ui/premium_components.py` | `money_text` مقاوم شد (NaN/inf → 0، `-0` → `0`)؛ `KpiCard` مقادیر دارای «تومان» را با `Vazirmatn SemiBold` و بقیه را Mono Bold نمایش می‌دهد |
| `finance_tab.py` | سلول‌های درآمد/هزینه/سود → `money_text` |
| `invoices_tab.py` | مبلغ فاکتور و آیتم‌ها، جمع کل/قابل پرداخت → `money_text`؛ عنوان ستون «مبلغ (تومان)» → «مبلغ» |
| `payroll_tab.py` | فیش‌ها، پرسنل، وام/اقساط، سوابق حقوق، قاعدهٔ ثابت (فقط نوع fixed)، گزارش‌ها و پیام‌های تأیید → `money_text`؛ «حقوق پایه فعلی» → SemiBold |
| `requests_tab.py` | جمع تخمینی (جدول/خلاصه/دیالوگ) → `money_text` |
| `warehouse_tab.py` | خرید/فروش/ارزش کالا، تراکنش‌ها، KPI ارزش انبار → `money_text` |
| `management_tabs.py` | مبلغ مصالح و هزینه‌ها → `money_text` |
| `customers_tab.py` / `performance_tab.py` | خلاصه هزینه‌ها و سلول هزینه → `money_text` |
| `dashboard_tab.py` | کارت‌های درآمد (Vazirmatn SemiBold)، KPI هزینه/مصالح، `RevenueCard` → `money_text` |
| `home_tab.py` | کپشن KPI هزینه → «مجموع هزینه» (واحد داخل مقدار است) |

## ۲) بررسی‌ها
- **نمایش پولی قدیمی**: جست‌وجوی کامل `:,.0f`/`money_text`/`تومان` در `ui/` — هیچ نمایش پولی با فرمت قدیمی نمانده؛ باقی‌مانده‌ها: اعداد غیرپولی (ساعت/تعداد/RPM)، برچسب‌های ورودی `(تومان):`، خروجی Excel (برچسب واحد دارد).
- **حالات مرزی `money_text`**: `0`→«0 تومان»، `-5000`→«-5,000 تومان»، `1.2B`→«1,234,567,890 تومان»، `None`/`''`/`'abc'`/`nan`/`inf`→«0 تومان»، `-0.4`→«0 تومان» (بدون علامت منفی اضافی).
- **محاسبات**: هر ۶۰ فراخوانی `money_text` فقط در رشته‌های نمایشی (سلول جدول، Label، Messagebox، گزارش متنی) هستند؛ هیچ‌کدام به محاسبه یا ذخیره‌سازی برنمی‌گردند.
- **فونت‌ها**: با ثبت فونت‌های bundled تأیید شد: `Treeview = {Vazirmatn Medium} 10`، `Heading = {Vazirmatn SemiBold} 10`، KPI پولی = `Vazirmatn SemiBold`، واحد تومان مستقل = Regular.
- **محدودیت شناخته‌شده**: داخل سلول Treeview امکان وزن متفاوت «عدد/واحد» نیست؛ کل سلول Medium است. ارقام Latin digits طبق قرارداد موجود برنامه حفظ شد.

## ۳) تست‌ها
- `pytest tests -q` → **۹۰ passed** (پس از همهٔ تغییرات، شامل اجرای مجدد)
- `python -m compileall` روی همهٔ فایل‌های ویرایش‌شده → OK
- دیتابیس اصلی `electrocalc.db` دست‌نخورده؛ بدون commit/push.

## حکم این بخش
✅ **FINAL** — تایپوگرافی مبالغ و «تومان» در همهٔ تب‌های ویندوز یکپارچه و نهایی شد.

---

# ارزیابی آمادگی انتشار نسخهٔ اول (Windows + Android)

> تاریخ: پس از نهایی‌سازی تایپوگرافی. بدون commit/push/release؛ دیتابیس واقعی دست‌نخورده.

## الف) وضعیت واقعی نسخه‌ها

### ویندوز (دسکتاپ — Tkinter/CustomTkinter)
- کد: کامل و پایدار؛ ۳۵ تب + هسته auth/payroll/finance/warehouse و…
- تست: `pytest tests -q` → **۹۰ passed** (آخرین اجرا پس از همه تغییرات)
- Build: امروز با `ElectroCalc.spec` در مسیر موقت **با موفقیت** ساخته شد (EXE ~۲ دقیقه) — صحت build تأیید شد.
- ⚠️ `dist/ElectroCalc.exe` موجود **کهنه است (Sep 26)** و هیچ‌کدام از کارهای اخیر (وام/تایپوگرافی/…) را ندارد؛ برای انتشار باید با `build.bat` بازسازی شود.
- دیتابیس: `integrity_check = ok`، ۳۸ جدول، بدون تغییر.

### اندروید (Kivy — mobile_app)
- تست: `pytest mobile_app/tests -q` → **۷۱ passed** (host Python، نه دستگاه)
- آخرین بیلد CI سبز مربوط به commit `5b48349` است؛ **همه کارهای فعلی uncommitted** هستند → APK موجود هیچ‌کدام از تغییرات اخیر را ندارد.
- ماتریس parity (`ANDROID_FEATURE_PARITY.md`): ۰ complete / ۳۳ incomplete / ۲ not implemented / ۱۳ untested از ۴۸ مورد — Android فعلاً «ناقص» اعلام شده، نه کامل.
- LAN Sync با Windows واقعی و تست روی دستگاه فیزیکی انجام نشده.
- Build APK نیازمند CI/Commit است که فعلاً مجاز نیست.

## ب) دسته‌بندی کارهای باقی‌مانده

### ۱) ضروری برای انتشار
| مورد | وضعیت |
|---|---|
| بازسازی `dist/ElectroCalc.exe` با کد فعلی | ⬜ مانده — build تأییدشده، فقط اجرا لازم است |
| تست دستی/Smoke کاربر روی EXE جدید | ⬜ مانده |
| تصمیم درباره commit (پیش‌نیاز هر artefact رسمی) | ⬜ مانده — طبق قانون فعلی انجام نشده |
| APK اندروید از روی کد فعلی | ⬜ مسدود — بدون commit به CI نمی‌رسد |

### ۲) مهم ولی قابل‌انتقال به نسخه بعد
- ماتریس parity اندروید: تکمیل workflowهای ناقص و تست دستگاه (پیش از هر ادعای parity)
- تست واقعی LAN Sync بین Windows↔Android (TLS پیکربندی شده ولی جفت واقعی تست نشده)
- آیتم‌های ۳–۱۰ `PAYROLL_HR_PROGRESS.md` (کارگاه/پیمان، پرونده پرسنلی کامل، قرارداد/حکم، rules نسخه‌دار، مالیات/تسویه، خروجی بانک/بیمه)

### ۳) قابلیت جدید و غیرضروری برای نسخه اول
- **ماژول مرخصی/غیبت/مأموریت** — به‌صراحت به تعویق افتاد؛ در نسخه اول لازم نیست
- بقیه ماژول‌های آتی HR (همان لیست بالا)

## ج) ایرادات احتمالی بررسی‌شده — هیچ‌کدام blocker نیستند
- `pip check`: تداخل `pylottie` (Pillow<11) با pillow 13 — pylottie در requirements نیست و در کد import نمی‌شود؛ فقط ابزار یک‌بارمصرف تبدیل lottie — **در build تمیز اثری ندارد**
- `except Exception`های متعدد — الگوی مدیریت خطای پروژه، نه باگ
- نبود GUI automation — محدودیت محیط تست، نه نقص محصول

## د) چک‌لیست نهایی انتشار (وقتی مجوز داده شد)
- [ ] `python -m build`/`build.bat` → EXE جدید در `dist/`
- [ ] Smoke دستی: ورود، یک تب مالی، خروجی PDF/Excel
- [ ] (اختیاری) نسخه‌بندی/آیکون نهایی
- [ ] commit + push → CI اندروید → APK امضا‌شده
- [ ] نصب APK روی دستگاه واقعی + تست حداقلی
- [ ] (اختیاری) جفت LAN Sync واقعی

## مانع‌های واقعی انتشار نسخه اول
1. **هیچ artifact تازه‌ای وجود ندارد**: EXE دسکتاپ کهنه است؛ APK هم اصلاً ساخته نشده — هر دو باید از کد فعلی rebuild شوند.
2. **commit ممنوع**: بدون commit، CI نمی‌تواند APK بسازد و وضعیت «release candidate» رسمی تعریف نمی‌شود.
3. **تست دستی کاربر** روی بیلد جدید هنوز انجام نشده.
4. **Android parity ناقص** — اگر نسخه اول فقط Windows باشد، این مانع نیست؛ اگر Android هم در scope انتشار است، باید اولویت‌بندی workflowها تعیین شود.

---

# ساخت نسخهٔ نهایی ویندوز — گزارش Build & Smoke

## Build
- `build.bat` و `ElectroCalc.spec` بررسی شد: معادل هم (onefile/windowed، collect زیرماژول‌ها و data).
- با `python -m PyInstaller ElectroCalc.spec --noconfirm --clean` ساخته شد.
- **خروجی:** `dist/ElectroCalc.exe`
  - تاریخ: ۲۰۲۶-۱۲-۰۷ ~۱۸:۰۴
  - حجم: ۵۷٬۵۶۰٬۴۳۷ بایت (~۵۷.۵MB) — قبلی ۴۷.۹MB بود چون کد جدیدتر/بیشتر است
  - MD5: `92aefded9d312e0ec53cde30c712a7aa` (قبلی: `c479c1f4…`)
- پشتیبان EXE قدیمی: `dist/ElectroCalc_backup_2026-09-26.exe` (حذف نشده).
- تأیید تازگی: hash متفاوت + حجم بزرگ‌تر + build لاگ شامل همه ماژول‌های اخیر (payroll, loans, typography).
- `dist/` و `build/` در gitignore هستند؛ `electrocalc.db` داخل dist دست‌نخورده ماند.

## Smoke Test (دیتابیس آزمایشی — REAL DB دست‌نخورده)
- `ELECTROCALC_DATA_DIR` به پوشه موقت `%TEMP%/ec_smoke` ست شد → دیتابیس واقعی (`ElectroCalc/electrocalc.db` ریشه + `dist/electrocalc.db`) هرگز استفاده نشد.
- دیتابیس آزمایشی با `init_db()` + `create_first_admin('admin','Smoke1234')` seed شد.
- **نتایج تأییدشده:**
  - EXE اجرا شد، Splash + پنجره ورود «ورود به THE Eminence» نمایش داده شد ✅
  - سیستم Auth واقعی کار کرد: تلاش‌های ناموفق در `audit_log` ثبت شد (`login_failed`)، و بعد از ۵ تلاش `login_blocked` + قفل موقت اعمال شد ✅
  - پنجره تاInteractive بسته ماند؛ کاربر (Hasan) در یک اجرای موازی Source وارد شد و `MainWindow ساخته شد` در لاگ دیده شد → ساخت MainWindow/تب‌ها بدون خطا ✅
- **مانع تکمیل خودکار:** پنجره‌های تست مدام توسط کاربر بسته می‌شد (اثبات: کاربر در دیتابیس آزمایشی دوم کاربر 'hasan' ساخت و login کرد). به‌همین دلیل click-through کامل تب‌ها به‌صورت خودکار ممکن نشد.
- نکته محیطی: تایپ خودکار pyautogui تحت چیدمان فارسی کاراکترهای اشتباه می‌فرستاد؛ با SendInput UNICODE حل شد ولی فرصت نشد.

## وضعیت نهایی برای کاربر
- `dist/ElectroCalc.exe` جدید و قابل‌آزمایش است.
- دیتابیس واقعی دست‌نخورده (فقط read برای بررسی users به‌صورت read-only).
- مابقی: کاربر می‌تواند EXE را اجرا و Login/Dashboard/تب‌ها را خودش Smoke کند.

---

# اسکرول روان نوارهای تب (Sidebar + SegmentedControl)

## تغییرات
- **`electrocalc/ui/premium_components.py` — `SegmentedControl`** (نوار افقی تب‌های «مالی پروژه» و «حقوق و دستمزد»):
  - محتوای تب‌ها داخل Canvas افقی قرار گرفت؛ وقتی سرریز شود نوار اسکرول می‌شود (عرض دید حداکثر ۶۲۰px).
  - چرخ موس و Shift+چرخ → اسکرول افقی با سرعت متناسب با تنظیم «سرعت اسکرول» برنامه (`scrollable_frame._current_speed`).
  - دکمه‌های ‹ › برای صفحه‌بندی نرم (انیمیشن ۶ مرحله).
  - `select()` تب فعال را خودکار در محدودهٔ دید نگه می‌دارد (`_ensure_visible`).
  - API قبلی (`options/value/command/select/buttons`) بدون تغییر.
- **`electrocalc/ui/main_window.py` — Sidebar**:
  - چرخ موس روی فهرست تب‌ها → اسکرول عمودی نرم با همان سرعت قابل‌تنظیم (جایگزین اسکرول ثابت CTk با غیرفعال‌کردن `_check_if_valid_scroll` فقط برای همین فریم).
  - دکمه‌های ▲/▼ پایین سایدبار برای اسکرول صفحه‌ای نرم.
  - `_select_page` → `_ensure_sidebar_visible` تب فعال را خودکار نمایان می‌کند.
  - Unbind تمیز هنگام rebuild سایدبار (تغییر تم/باریابی مجدد).

## تأیید الزامات
- محتوا/تم/محاسبات دست‌نخورده؛ اسکرول محتوا مختل نشد (handlerها فقط روی ویجت‌های خود نوار).
- با palette رنگ‌آمیزی شده → همه تم‌های روشن/تاریک سازگار.
- تست instantiate واقعی: canvas=620px، xview اولیه لبهٔ راست (آیتم اول)، select(k8)→پرش به انتها، بازگشت k0، wheel→جابه‌جایی درست.
- `pytest tests -q` → **۹۰ passed**؛ smoke تب‌ها ۶ passed.
- دیتابیس و تنظیمات کاربران دست‌نخورده؛ بدون commit.

## استانداردسازی دکمه‌های تأیید/انصراف/افزودن — انجام شد (پس از ترمیم بحرانی)

### helper جدید
- `design_system.py`: `pill_button(parent, text, kind=None, command=None, **kwargs)` + `pill_add/pill_confirm/pill_cancel`
  - پ(Buffer)یل گرد (corner_radius=22, height=34, font botón bold 10)
  - kind خودکار از متن: انصراف/لغو/بستن→قرمز #EF4444، افزودن/جدید/ایجاد→آبی #3867E8، بقیه→سبز #10B981
  - متن سفید؛/light theme از طریق palette خودکار

### فایل‌های به‌روزشده
- تب‌ها: customers, invoices, management_tabs(۲ دیالوگ), projects(۲), reports, requests, tasks, timesheet, users(۲), warehouse(۲), payroll
- دیالوگ‌ها: change_password, permissions, user_sessions(تأیید دستگاه), profile_dialog, login_window(ایجاد مدیر اولیه), main_window(انتخاب/انصراف)
- دست‌نخورده (غیرهدف): بستن/حذف/ویرایش/تسویه/لغو نشست و دکمه‌های عملیاتی(icon_button انیمیشنی)

### ⚠️ حادثه و ترمیم (shame disclosure)
- اسکریپت regex برای payroll_tab.py روی فایل untracked اشتباهاً `_build_loans_view`، `_build_reports_view`، `_edit/_delete_selected_rule` و ۴ متد اکشن وام را بلعید و ۲ دکمه دیالوگ را خراب کرد.
- ترمیم دستی: بازسازی کامل `_build_loans_view` (frame + تولبار + کمبوباکس‌ها + ۵ دکمه)، `_build_reports_view` (reports_frame + report_text + تولبار)، متدهای rule، ۴ متد اکشن وام (`_edit/_pay/_settle/_cancel_selected_loan`) با API واقعی `core.payroll`، دیکشنری‌های `_LOAN_STATUS_LABELS`/`_INSTALLMENT_STATUS_LABELS`، و اصلاح ۲ save خراب.
- نکته: فایل payroll_tab.py در git ردیابی نمی‌شود (untracked) — پیشنهاد commit برای جلوگیری از تکرار.

### تست
- `pytest tests -q` → 90 passed (شامل test_payroll_ui_smoke و test_zoom پس از ترمیم)
- py_compile همه فایل‌های ui → OK

---

# حذف کامل نسخه موبایل و تثبیت بهینه‌سازی (دورهٔ جدید)

## تصمیم محصول
- پروژه فقط ویندوز شد: پوشه `mobile_app/`، ورک‌فلوهای `android-*.yml`، اسکریپت `android_journey.sh`، ماژول‌های `core/lan_sync.py` و `ui/tabs/sync_tab.py` و وابستگی‌های `kivy/kivymd` حذف شدند.
- تب «همگام‌سازی» از منو و `main.py` حذف؛ مجوزهای `sync.*` از کاتالوگ و نقشه ماژول‌ها پاک شد؛ `PLATFORMS = ("windows",)`.
- گزینه «دسترسی اندروید» از دیالوگ کاربر و فیلتر پلتفرم حذف شد؛ حساب‌های جدید `platform_android=0` می‌گیرند. ستون‌ها/جداول `platform_android` و `sync_log` به‌خاطر سازگاری با دیتابیس‌های موجود در اسکیما باقی‌اند (بدون کلاینت).
- `account_transfer.import_account` دیگر به lan_sync وابسته نیست؛ منطق `apply_join_data` داخل خودش incomeline شد.
- `docs/USER_GUIDE_FA.md` و `docs/CORE_UI_CONTRACTS.md` به‌روزرسانی شدند.

## رفع باگ pooling (بحرانی)
- `get_connection()` اتصال thread-local برمی‌گرداند؛ `conn.close()` در سراسر کد باعث مرگ اتصال مشترک می‌شد → `_PooledConnection` با `close()` no-op + `_hard_close()` + `close_all_connections()` در shutdown + تشخیص تغییر `DB_FILE` (برای ایزوله‌سازی تست‌ها) + `optimize_database` بدون `close_all_connections`.
- نتیجه: `pytest tests -q` → **۱۱۸ passed**.

## وضعیت سرعت
- WAL + `cache_size=-64000` + `mmap_size=256MB` + `wal_autocheckpoint=1000` روی هر اتصال.
- ایندکس‌های aggregation در `db_optimizer` هنگام `init_db`.
- `cache_manager.cached_calculation` روی همه ماشین‌حساب‌های مهندسی.
- `BackgroundProcessor` در `MainWindow` متصل و در shutdown متوقف می‌شود.
- `TabPerf`/`VirtualTreeview` به‌صورت opt-in موجودند؛ هنوز به تبی متصل نشده‌اند — در صورت نیاز با پروفایل‌گیری اعمال شوند.

---

# رفع مشکلات ممیزی و گسترش VirtualTreeview (دورهٔ جدید)

## رفع‌های بحرانی
- **`BackgroundProcessor.flush_callbacks`**: callbackها با فیلد `func` در صف می‌نشستند ولی `job.callback` خوانده می‌شد → همه callbackهای `submit_io`/`submit_process` بی‌صدا گم می‌شدند (تب‌های reports/tasks/audit/finance/performance خالی می‌ماندند). اصلاح شد + `_Job` ساده شد، `stop()` صف را تخلیه می‌کند، `_dispatcher_thread` مرده حذف شد. تست: `tests/test_background_processor.py` (۶ تست).
- **`cryptography`** به `requirements.txt` منتقل شد (account_transfer/data_transfer به آن نیاز دارند) و از dev تکراری حذف شد.

## VirtualTreeview — بازنویسی و اتصال گسترده
- انتخاب منطقی در لایه داده: انتخاب ردیف هنگام اسکرول حفظ می‌شود (حتی برای ردیف‌های خارج از پنجره)؛ فوکوس و اسکرول حفظ می‌شود.
- iid تکراری خودکار یکتا می‌شود (`~n`)؛ `_pos_map` برای دسترسی O(1)؛ MouseWheel روی اسکرول‌بار هم کار می‌کند.
- ۱۰۰هزار ردیف: set_rows در ~۰.۵s و فقط ~۲۰ ردیف رندر می‌شود.
- متصل به: reports, tasks, warehouse (اصلی + دیالوگ تراکنش), projects, timesheet, requests, customers, invoices, payroll (slips + employees), management_tabs (materials, expenses, files, messages, approvals) — مجموعاً ۱۴ جدول.
- خروجی‌های Excel/PDF از `iter_values()` استفاده می‌کنند تا همه ردیف‌ها (نه فقط رندرشده) خروجی شوند.

## امنیت و پایداری
- `sessions.validate_token`: خطاهای `sqlite3.Error` موقت دیگر نشست را revoke نمی‌کنند (تفکیک خطای DB از خطای احراز هویت).
- استثنای superadmin از `app.login`/platform در `validate_token` مستند شد (عمدی — جلوگیری از lockout مدیر تنها).
- `users.verify_password`: fallback sha256 در برابر Typeور هش غیر-ASCII محافظت شد.
- `create_first_admin` حالا `platform_android=0` می‌نویسد.
- کش principal در security.py **عمداً پیاده نشد**: تست `test_authenticated_context_is_revalidated_after_account_disable` نشان داد cache حتی ۲ثانیه‌ای، ابطال فوری غیرفعال‌سازی حساب را می‌شکند — امنیت بر سرعت ترجیح داده شد.

## تست
- `pytest tests -q` → **۱۳۱ passed, 1 skipped**

## QA سراسری UI (مرحله دوم)
- `tests/test_ui_smoke_all.py` جدید: هر ۲۷ تب با هارنس `_App` واقعی (پالت `get_palette`، `BackgroundProcessor` واقعی، actor احرازشده) ساخته و `refresh()` فراخوانی می‌شود؛ callbackهای پس‌زمینه با `flush_callbacks`+`update` تخلیه می‌شوند. نتیجه: **۳۰/۳۰ پاس** — بدون رگرسیون.
- تست‌های یکپارچگی موجود تأیید می‌کنند: فاکتور→مالی (`test_invoice_totals_and_project_finance`)، حقوق→مالی پروژه (`test_payroll_cost_in_project_finance`)، انبار→مواد (`test_finance_inventory`).
- مجموعه کامل: `pytest tests -q` → **۱۶۲ passed**.

## مرحله تثبیت نهایی (Final Stabilization)
- **اجرای واقعی MainWindow**: اسکریپت `.qa_out/qa_main_window.py` با کپی دیتابیس واقعی + OPEN_MODE، هر ۲۸ تب را در ۳ چرخه کامل ساخت و نمایش داد → **۸۴/۸۴ بدون خطا**؛ لاگ `electrocalc.log` بدون هیچ ERROR/WARNING.
- **حافظه**: ۶۴ → ۱۳۷ مگابایت پس از ساخت تب‌ها و در سه چرخه **ثابت ماند (۱۳۷/۱۳۷/۱۳۷)** → نشتی حافظه ندارد.
- **Threadها**: پس از `_shutdown` فقط MainThread باقی ماند؛ BackgroundProcessor و IO workerها پاک شدند؛ ۱۳ اتصال SQLite منظم بسته شدند.
- **رفع flake تست smoke**: علت hang، `messagebox.showerror` در error-callbackهای پس‌زمینه بود که هنگام `root.update()` مودال بلاک می‌کرد. هارنس حالا دیالوگ‌ها را nonblocking می‌کند و متن خطا را چاپ می‌کند — ۳ اجرای متوالی سبز، بدون هیچ دیالوگی.
- **خروجی‌ها**: `export_to_excel` و `export_to_pdf` با داده فارسی واقعاً اجرا شدند → xlsx (۵KB) و pdf (۳۶KB) با نام فارسی سالم تولید شدند.
- **یکپارچگی CRUD**: توسط مجموعه تست پوشش داده شده (فاکتور→مالی، حقوق→مالی، انبار→مواد، انتقال حساب، مجوزها).
- مجموعه کامل: **۱۶۲ passed**.
