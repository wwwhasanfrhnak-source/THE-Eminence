"""کاتالوگ توسعه‌پذیر مجوزها و نگاشت مجوزهای قدیمی.

این ماژول هیچ وابستگی به پایگاه داده ندارد تا هم در مهاجرت و هم در
لایه‌های UI/API بدون ایجاد import حلقه‌ای قابل استفاده باشد.
"""

# (کلید، برچسب فارسی، توضیح کوتاه)
PERMISSION_GROUPS = [
    ("general", "عمومی", [
        ("app.login", "ورود به برنامه", "اجازه ورود به نسخه دسکتاپ یا موبایل"),
        ("home.view", "مشاهده خانه", "صفحه خانه و خلاصه وضعیت"),
        ("dashboard.view", "مشاهده داشبورد", "داشبورد مدیریتی و شاخص‌ها"),
        ("notifications.view", "مشاهده اعلان‌ها", "اعلان‌های داخل برنامه"),
        ("global_search.use", "جست‌وجوی سراسری", "جست‌وجو در همه بخش‌ها"),
        ("profile.view", "مشاهده پروفایل", "مشاهده اطلاعات حساب شخصی"),
        ("profile.edit", "ویرایش پروفایل شخصی", "تغییر نام، تلفن، تصویر و عنوان"),
        ("settings.personal", "تنظیمات شخصی", "تم، اسکرول و تنظیمات شخصی"),
        ("timer.use", "استفاده از تایمر خودکار", "ثبت خودکار ورود و خروج"),
    ]),
    ("projects", "پروژه‌ها", [
        ("projects.view", "مشاهده پروژه‌ها", ""),
        ("projects.create", "ایجاد پروژه", ""),
        ("projects.edit", "ویرایش پروژه", ""),
        ("projects.delete", "حذف پروژه", ""),
        ("projects.members", "تخصیص اعضا", ""),
        ("projects.technical", "مشاهده اطلاعات فنی", ""),
        ("projects.export", "دریافت خروجی پروژه", ""),
    ]),
    ("reports", "گزارش‌ها", [
        ("reports.view", "مشاهده گزارش‌ها", ""),
        ("reports.create", "ثبت گزارش", ""),
        ("reports.edit", "ویرایش گزارش", ""),
        ("reports.delete", "حذف گزارش", ""),
        ("reports.approve", "تأیید گزارش", ""),
        ("reports.export", "دریافت خروجی گزارش", ""),
    ]),
    ("finance", "مالی", [
        ("finance.view", "مشاهده امور مالی", ""),
        ("finance.income.create", "ثبت درآمد", ""),
        ("finance.expense.create", "ثبت هزینه", ""),
        ("finance.expense.edit", "ویرایش هزینه", ""),
        ("finance.expense.delete", "حذف هزینه", ""),
        ("finance.reports_view", "مشاهده گزارش مالی", ""),
        ("finance.export", "دریافت خروجی مالی", ""),
        ("finance.salaries", "مشاهده حقوق و دستمزد", ""),
    ]),
    ("invoices", "فاکتورها", [
        ("invoices.view", "مشاهده فاکتورها", ""),
        ("invoices.create", "ایجاد فاکتور", ""),
        ("invoices.edit", "ویرایش فاکتور", ""),
        ("invoices.delete", "حذف فاکتور", ""),
        ("invoices.approve", "تأیید فاکتور", ""),
        ("invoices.export", "دریافت خروجی فاکتور", ""),
    ]),
    ("warehouse", "انبار", [
        ("warehouse.view", "مشاهده موجودی", ""),
        ("warehouse.create", "ثبت تجهیزات", ""),
        ("warehouse.edit", "ویرایش تجهیزات", ""),
        ("warehouse.delete", "حذف تجهیزات", ""),
        ("warehouse.stock_in", "ثبت ورود کالا", ""),
        ("warehouse.stock_out", "ثبت خروج کالا", ""),
        ("warehouse.manage", "مدیریت کامل انبار", "دسترسی کامل به همه عملیات انبار"),
        ("warehouse.reports_view", "مشاهده گزارش انبار", ""),
        ("warehouse.export", "دریافت خروجی انبار", ""),
    ]),
    ("customers", "مشتریان", [
        ("customers.view", "مشاهده مشتریان", ""),
        ("customers.create", "ایجاد مشتری", ""),
        ("customers.edit", "ویرایش مشتری", ""),
        ("customers.delete", "حذف مشتری", ""),
        ("customers.export", "دریافت خروجی مشتریان", ""),
    ]),
    ("timesheets", "ساعات کار", [
        ("timesheets.view", "مشاهده ساعات کار", ""),
        ("timesheets.create", "ثبت ساعت کار", ""),
        ("timesheets.edit", "ویرایش ساعت کار", ""),
        ("timesheets.delete", "حذف ساعت کار", ""),
        ("timesheets.approve", "تأیید ساعت کار", ""),
        ("timesheets.export", "دریافت خروجی ساعات کار", ""),
    ]),
    ("materials", "مصالح", [
        ("materials.view", "مشاهده مصالح", ""),
        ("materials.create", "ثبت مصالح", ""),
        ("materials.edit", "ویرایش مصالح", ""),
        ("materials.delete", "حذف مصالح", ""),
        ("materials.approve", "تأیید مصالح", ""),
        ("materials.export", "دریافت خروجی مصالح", ""),
    ]),
    ("files", "فایل‌ها", [
        ("files.view", "مشاهده فایل‌ها", ""),
        ("files.upload", "بارگذاری فایل", ""),
        ("files.edit", "ویرایش اطلاعات فایل", ""),
        ("files.delete", "حذف فایل", ""),
    ]),
    ("messages", "پیام‌ها", [
        ("messages.view", "مشاهده پیام‌ها", "صندوق دریافت و ارسال"),
        ("messages.send", "ارسال پیام", "ارسال پیام به کاربران دیگر"),
    ]),
    ("requests", "درخواست مصالح", [
        ("requests.view", "مشاهده درخواست‌ها", ""),
        ("requests.create", "ثبت درخواست", ""),
        ("requests.edit", "ویرایش درخواست", ""),
        ("requests.approve", "تأیید درخواست", ""),
        ("requests.delete", "حذف درخواست", ""),
        ("requests.export", "دریافت خروجی درخواست‌ها", ""),
    ]),
    ("payroll", "حقوق و دستمزد", [
        ("payroll.view", "مشاهده حقوق و دستمزد", "صفحه اصلی و فیش‌های حقوقی"),
        ("payroll.employees.manage", "مدیریت پرسنل", "تعریف و ویرایش اطلاعات پرسنل"),
        ("payroll.rules.manage", "مدیریت قوانین و فرمول‌ها", "تعریف و ویرایش فرمول‌ها و قوانین حقوقی"),
        ("payroll.attendance.manage", "مدیریت حضور و غیاب", "ثبت و ورود ساعات کارکرد و شیفت‌ها"),
        ("payroll.create", "ایجاد دوره حقوق", "ایجاد دوره محاسبات حقوق و دستمزد"),
        ("payroll.edit", "ویرایش دوره و فیش‌ها", "ثبت و ویرایش فیش‌های حقوقی دوره"),
        ("payroll.calculate", "محاسبه و صدور حقوق", "ایجاد دوره حقوق و صدور فیش‌ها"),
        ("payroll.approve", "تأیید و نهایی‌سازی", "تأیید دوره و تغییر وضعیت پرداخت"),
        ("payroll.unlock", "باز کردن قفل دوره حقوق", "امکان باز کردن قفل دوره‌های تأییدشده با تأیید مدیر"),
        ("payroll.pay", "ثبت پرداخت حقوق", "ثبت وضعیت پرداخت‌شده برای دوره تأییدشده"),
        ("payroll.delete", "حذف دوره حقوق", "حذف دوره‌های پیش‌نویس"),
        ("payroll.settings", "تنظیمات مالیات و بیمه", "تعریف سقف معافیت، نرخ بیمه و پله‌های مالیاتی"),
        ("payroll.export", "دریافت خروجی و فیش PDF", "دریافت فیش حقوقی PDF و فایل اکسل"),
        ("payroll.loans.manage", "مدیریت وام و مساعده", "ثبت وام/مساعده، جدول اقساط، تسویه و لغو"),
        ("payroll.leave.manage", "مدیریت مرخصی و مأموریت", "ثبت و تأیید/رد درخواست مرخصی، غیبت و مأموریت و مانده استحقاقی"),
        ("payroll.workshops.manage", "مدیریت کارگاه و پیمان", "تعریف کارگاه، ردیف‌های پیمان و تخصیص کارکنان"),
    ]),
    ("tasks", "وظایف", [
        ("tasks.view", "مشاهده وظایف", ""),
        ("tasks.create", "ایجاد وظیفه", ""),
        ("tasks.edit", "ویرایش وظیفه", ""),
        ("tasks.delete", "حذف وظیفه", ""),
    ]),
    ("calendar", "تقویم کارگاه", [
        ("calendar.view", "مشاهده تقویم", ""),
        ("calendar.manage", "مدیریت تقویم", ""),
    ]),
    ("calculators", "ماشین‌حساب‌ها", [
        ("calculators.view", "استفاده از ماشین‌حساب‌ها", "همه محاسبات مهندسی"),
    ]),
    ("education", "آموزش", [
        ("education.view", "مشاهده آموزش", "مطالب آموزشی مبانی برق"),
    ]),
    ("performance", "عملکرد", [
        ("performance.view", "مشاهده عملکرد", ""),
        ("performance.view_all", "مشاهده عملکرد همه کاربران", "شامل نمودار و جدول همه مهندسان"),
        ("performance.export", "دریافت خروجی عملکرد", ""),
    ]),
    ("sync", "همگام‌سازی", [
        ("sync.view", "مشاهده همگام‌سازی", ""),
        ("sync.manage", "مدیریت همگام‌سازی", "اتصال و تبادل با دستگاه‌ها"),
    ]),
    ("users", "کاربران و مجوزها", [
        ("users.view", "مشاهده کاربران", ""),
        ("users.create", "ایجاد حساب", ""),
        ("users.edit", "ویرایش حساب", ""),
        ("users.permissions", "تغییر مجوزها", ""),
        ("users.disable", "غیرفعال‌کردن یا مسدودسازی", ""),
        ("users.sessions", "مدیریت نشست‌ها و دستگاه‌ها", ""),
        ("users.activity", "مشاهده فعالیت کاربران", ""),
    ]),
    ("system", "سیستم", [
        ("approvals.view", "مشاهده تأییدها", ""),
        ("approvals.manage", "مدیریت تأییدها", ""),
        ("audit.view", "مشاهده گزارش فعالیت", ""),
        ("audit.manage", "مدیریت گزارش فعالیت", ""),
        ("settings.view", "مشاهده تنظیمات", ""),
        ("settings.manage", "مدیریت تنظیمات", ""),
        ("company.view", "مشاهده اطلاعات شرکت", ""),
        ("company.edit", "ویرایش اطلاعات شرکت", ""),
        ("backup.view", "مشاهده پشتیبان‌ها", ""),
        ("backup.create", "ایجاد پشتیبان", ""),
        ("backup.restore", "بازیابی پشتیبان", ""),
        ("backup.delete", "حذف پشتیبان", ""),
        ("database.health", "مشاهده سلامت پایگاه داده", ""),
        ("database.manage", "مدیریت پایگاه داده", ""),
        ("exports.data", "خروجی سراسری PDF/Excel", "دریافت خروجی از هر بخش"),
    ]),
]

PERMISSION_LABELS = {
    key: label
    for _category, _title, items in PERMISSION_GROUPS
    for key, label, _help in items
}
PERMISSION_HELP = {
    key: help_text
    for _category, _title, items in PERMISSION_GROUPS
    for key, _label, help_text in items
}
CATEGORY_LABELS = {key: title for key, title, _items in PERMISSION_GROUPS}
ALL_PERMISSIONS = tuple(PERMISSION_LABELS)
PERMISSION_KEYS = frozenset(ALL_PERMISSIONS)

# مجوزهای قدیمی که ممکن است در ستون users.permissions یا کدهای قبلی باشد.
LEGACY_ALIASES = {
    "create_project": "projects.create",
    "edit_any_project": "projects.edit",
    "delete_project": "projects.delete",
    "view_all_projects": "projects.view",
    "create_report": "reports.create",
    "approve_reports": "reports.approve",
    "view_all_reports": "reports.view",
    "edit_expenses": "finance.expense.edit",
    "view_all_expenses": "finance.view",
    "manage_users": "users.view",
    "view_salaries": "finance.salaries",
    "export_data": "exports.data",
    "use_auto_timer": "timer.use",
    # نام‌های کوتاه که در نسخه‌های قدیمی UI استفاده می‌شدند.
    "projects.view": "projects.view",
    "reports.view": "reports.view",
    "finance.view": "finance.view",
    "invoices.view": "invoices.view",
    "warehouse.view": "warehouse.view",
    "users.view": "users.view",
}

# نگاشت ماژول تب به مجوز مشاهده. برای هر ۲۵ صفحه فعلی مقدار مشخص وجود دارد.
TAB_PERMISSIONS = {
    "electrocalc.ui.tabs.home_tab": "home.view",
    "electrocalc.ui.tabs.calendar_tab": "calendar.view",
    "electrocalc.ui.tabs.projects_tab": "projects.view",
    "electrocalc.ui.tabs.reports_tab": "reports.view",
    "electrocalc.ui.tabs.timesheet_tab": "timesheets.view",
    "electrocalc.ui.tabs.materials_tab": "materials.view",
    "electrocalc.ui.tabs.expenses_tab": "finance.view",
    "electrocalc.ui.tabs.files_tab": "files.view",
    "electrocalc.ui.tabs.messages_tab": "messages.view",
    "electrocalc.ui.tabs.requests_tab": "requests.view",
    "electrocalc.ui.tabs.calculator_tab": "calculators.view",
    "electrocalc.ui.tabs.scientific_tab": "calculators.view",
    "electrocalc.ui.tabs.sync_tab": "sync.view",
    "electrocalc.ui.tabs.dashboard_tab": "dashboard.view",
    "electrocalc.ui.tabs.performance_tab": "performance.view",
    "electrocalc.ui.tabs.finance_tab": "finance.reports_view",
    "electrocalc.ui.tabs.invoices_tab": "invoices.view",
    "electrocalc.ui.tabs.warehouse_tab": "warehouse.view",
    "electrocalc.ui.tabs.approvals_tab": "approvals.view",
    "electrocalc.ui.tabs.customers_tab": "customers.view",
    "electrocalc.ui.tabs.users_tab": "users.view",
    "electrocalc.ui.tabs.company_tab": "company.view",
    "electrocalc.ui.tabs.backup_tab": "backup.view",
    "electrocalc.ui.tabs.audit_tab": "audit.view",
    "electrocalc.ui.tabs.health_tab": "database.health",
    "electrocalc.ui.tabs.settings_tab": "settings.view",
    "electrocalc.ui.tabs.payroll_tab": "payroll.view",
    "electrocalc.ui.tabs.tasks_tab": "tasks.view",
    "electrocalc.ui.tabs.education_tab": "education.view",
}

# مجوزهای پیش‌فرض فقط برای مهاجرت کاربران فعلی و کاربران آزمایشی دیکشنری.
# کاربران واقعی پس از مهاجرت، مجوز صریح در user_permissions دارند.
_VIEW_COMMON = (
    "home.view", "calendar.view", "projects.view", "reports.view",
    "timesheets.view", "materials.view", "finance.view", "files.view",
    "requests.view", "calculators.view", "education.view", "sync.view",
    "settings.view", "settings.personal", "profile.view", "profile.edit",
    "notifications.view", "global_search.use", "app.login",
)
_VIEW_ENGINEER = _VIEW_COMMON + ("projects.create", "reports.create", "timer.use")
_VIEW_VIEWER = _VIEW_COMMON

ROLE_MIGRATION_DEFAULTS = {
    "admin": list(ALL_PERMISSIONS),
    "engineer": list(dict.fromkeys(_VIEW_ENGINEER)),
    "viewer": list(dict.fromkeys(_VIEW_VIEWER)),
}

# کارهای مدیریتی که فقط مدیر اصلی می‌تواند به دیگران بدهد.
SUPERADMIN_ONLY_PERMISSIONS = frozenset({
    "users.permissions", "users.create", "users.edit", "users.disable",
    "users.sessions", "users.activity", "settings.manage",
    "database.manage", "backup.restore", "backup.delete", "audit.manage",
})

PLATFORMS = ("windows", "android")
PLATFORM_LABELS = {"windows": "ویندوز", "android": "اندروید"}
ACCOUNT_STATUSES = ("active", "disabled", "blocked", "archived", "deleted")
ACCOUNT_STATUS_LABELS = {
    "active": "فعال",
    "disabled": "غیرفعال",
    "blocked": "مسدود",
    "archived": "بایگانی",
    "deleted": "حذف شده",
}
