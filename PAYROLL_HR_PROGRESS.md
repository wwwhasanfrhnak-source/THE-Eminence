# HR/Payroll Development Progress

> **به‌روزرسانی:** بخش موبایل (`mobile_app/`) و همگام‌سازی LAN به‌طور کامل حذف شد؛
> پروژه فقط Windows است. ارجاع‌های تاریخی به `mobile_app` در این سند مربوط به
> وضعیت قبل از حذف است. آخرین اجرای تست: `pytest tests -q` → **۱۲۵ passed, 1 skipped**.

Branch: `android-build`  
Repo: `C:\Users\Hasan_farahnak\Desktop\برنامه برق\ElectroCalc`  
Git: many uncommitted changes exist; do NOT commit/push/merge/release. Preserve all working-tree changes.

## Verified baseline (this session)
- Windows tests: `python -m pytest tests -q` → **90 passed**
- Android tests: `python -m pytest mobile_app/tests -q` → **71 passed**
- Focused loans: `python -m pytest tests/test_payroll_loans.py -q` → **7 passed**
- Mobile loans: `python -m pytest mobile_app/tests/test_payroll_loans.py -q` → **1 passed**
- Real DB untouched; all tests use `tmp_path`/temp DB only.

## Completed in this workstream

### 1) Payroll templates (previous session, preserved)
- `payroll_templates` service in `electrocalc/core/payroll.py` + mobile re-export.
- `save_payroll_rule` UPDATE binding fix retained.

### 2) Loans & Advances module — FULLY IMPLEMENTED (this session)
- **Schema** (backward-compatible `CREATE TABLE IF NOT EXISTS` + indexes):
  - `payroll_loans`: employee_id, loan_type (`loan`|`advance`), title, principal,
    installment_count, installment_amount, first_due_date, status
    (`active`|`completed`|`cancelled`), notes, audit fields.
  - `payroll_loan_installments`: loan_id, installment_no (UNIQUE per loan),
    due_date, amount, paid_amount, status (`pending`|`partial`|`paid`|`cancelled`),
    paid_at, payroll_run_id, payroll_slip_id, payment_ref.
  - Added in BOTH `electrocalc/data/database.py` (`init_db`) and
    `mobile_app/database.py` (`initialize_database` + `_migrate_schema` indexes).
- **Permission**: new catalog key `payroll.loans.manage`
  ("مدیریت وام و مساعده") in `electrocalc/auth/catalog.py`; added to
  `mobile_app/permissions.py` SECTION_PERMISSIONS["payroll"]. Reads accept
  `payroll.view` OR `payroll.loans.manage`.
- **Service** in `electrocalc/core/payroll.py` (section «۷) وام و مساعده»):
  - `create_loan` — validation (employee active, type, principal>0,
    1–360 installments, ISO due date), auto schedule with last-installment
    rounding absorption, single transaction, audit `payroll_loan_create`.
  - `list_loans` / `get_loan` (with installments + remaining) /
    `update_loan` (title/notes always; schedule only before first settlement) /
    `cancel_loan` / `delete_loan` (blocked after any settlement) /
    `settle_loan` (early full settlement) / `record_loan_payment`
    (manual partial/full payment with overpay guard).
  - `get_due_loan_installments`, `get_employee_loan_balance`
    (outstanding/overdue/next due), `loan_summary` (portfolio totals).
  - Helpers `_add_months_iso`, `_loan_schedule`, `_loan_totals`,
    `_refresh_loan_status`, `_loan_auto_deduction`, `_settle_loan_allocations`.
- **Payslip integration**:
  - `save_slip_in_run`: if `loan_deduction` key is ABSENT from slip_data,
    auto-sums all unpaid installments due on/before period end (Jalali run
    period → Gregorian range, overdue catch-up included) and stores
    `loan_installments` allocations in `items_detail_json`. Explicit
    `loan_deduction` = manual override (no auto linkage).
  - `mark_payroll_run_paid`: settles each allocated installment
    (paid_amount capped at amount, payroll_run_id/slip_id/payment_ref stamped,
    loan auto-`completed` when fully paid) in the same transaction.
  - `_slip_with_details` exposes `loan_installments`.
- **Windows UI** (`electrocalc/ui/tabs/payroll_tab.py`):
  - New «وام و مساعده» segment: employee/status filters, loans tree
    (principal/outstanding/next due/status), installments tree, dialogs for
    create/edit, manual installment payment (with optional tracking ref),
    early settle, cancel. Buttons gated by `payroll.loans.manage`.
  - Slip dialog: «اقساط وام» field now optional — empty = automatic schedule
    deduction; typing a value = manual override.
- **Android UI** (`mobile_app/views/payroll_screen.py`):
  - New «وام و مساعده» tab: loan list with outstanding/next due, create
    dialog (personnel code, type, amounts, schedule), detail dialog with
    per-installment settle, settle-all and cancel actions.
  - Slip dialog: loan field empty = auto deduction.
- **Mobile binding** (`mobile_app/core/payroll.py`): all 11 loan functions
  forwarded + added to `__all__`.

## Files changed this session
- `electrocalc/data/database.py` — 2 new tables + 4 indexes
- `mobile_app/database.py` — 2 new tables + 4 indexes
- `electrocalc/auth/catalog.py` — `payroll.loans.manage`
- `mobile_app/permissions.py` — payroll section permission
- `electrocalc/core/payroll.py` — loan service + slip/run integration
- `mobile_app/core/payroll.py` — re-exports
- `electrocalc/ui/tabs/payroll_tab.py` — loans sub-tab + auto deduction UI
- `mobile_app/views/payroll_screen.py` — loans tab
- `tests/test_payroll_loans.py` — NEW (7 tests)
- `mobile_app/tests/test_payroll_loans.py` — NEW (1 test)
- `tests/test_payroll_ui_smoke.py` — added "loans" to subtab coverage

## Still NOT implemented / must continue
Priority order requested by user:
1. ~~Loans/advances/installments/due dates/outstanding balance~~ **DONE**
2. Leave/absence/mission balances, hourly/daily leave, approvals, aggregate recording.
3. Workshops and contract rows (`کارگاه`, `ردیف پیمان`) with settings and payroll cost reports.
4. Complete personnel file: identity/job, hire info, bank/insurance, family/dependents, change history, search/filter.
5. Contracts and personnel orders (`قرارداد`, `حکم کارگزینی`) with renewals and history.
6. Independent Eid/Severance/child-allowance module; versioned configurable rules only.
7. Tax exemptions/documents/history; no guessed legal rates.
8. Bank/insurance/tax exports and settlement (`تسویه‌حساب`) forms.
9. Full Windows UI and Android UI for all modules; avoid cluttered main payroll tab.
10. Finance/Dashboard/Reports integration.

## Rules for next session
- Re-check `git status`, branch, and existing uncommitted files before editing.
- Do not rework completed templates, the `save_payroll_rule` fix, or the loans module.
- For each module: DB schema + backward-compatible migration (Windows and mobile DB if needed), real service CRUD/validation/permissions/audit, tests on temp DB, then UI.
- Keep Windows/Android calculation parity via shared `electrocalc/core/payroll.py` and mobile binding.
- Do not claim completion without real tests.
- At end run Windows app and report honestly.
- **Next module: leave/absence/mission balances (item 2).** Suggested start:
  `leave_requests`/`leave_balances` tables in both DB inits, service section ۸ in
  `electrocalc/core/payroll.py`, permission e.g. `payroll.leave.manage`,
  feed approved leave hours into `attendance_records.leave_hours`, then UI tabs.

## ۱۴۰۴/۰۷/۲۵ — وضعیت فعلی (ادامه)

### انجام‌شده در این دور
- **مرخصی/غیبت/مأموریت**: جداول `leave_requests`/`leave_balances` (هر دو DB)، سرویس کامل (درخواست، تأیید/رد/لغو، مانده استحقاقی، اعمال روی attendance هنگام تأیید)، مجوز `payroll.leave.manage`، زیرتب «مرخصی و مأموریت» در ویندوز و اندروید، تست‌ها.
- **کارگاه‌ها و ردیف‌های پیمان**: جداول `workshops`/`contract_items`/`employee_work_assignments` (هر دو DB)، سرویس کامل (CRUD کارگاه/پیمان با محافظت حذف، تخصیص با بازه و درصد و جلوگیری از تداخل، `end_work_assignment`، `workshop_payroll_report` با سهم درصدی از فیش‌ها)، مجوز `payroll.workshops.manage`، زیرتب «کارگاه و پیمان» در ویندوز و اندروید، تست‌ها (Windows + mobile).

### تست‌ها
- `pytest tests -q` → ۱۰۰ passed
- `pytest mobile_app/tests -q` → ۷۳ passed

### باقی‌مانده
- پرونده پرسنلی کامل (قرارداد، احکام، افراد تحت تکفل، سوابق استخدامی)
- ماژول مستقل عیدی/سنوات/حق اولاد
- معافیت‌های مالیاتی و اسناد مالیاتی
- خروجی‌های بانکی/بیمه/مالیات و تسویه‌حساب کارکنان
- اتصال کامل گزارش‌ها به داشبورد/بخش مالی

## ۱۴۰۴/۰۷/۲۵ — پرونده پرسنلی (انجام‌شده)

- جداول `employee_contracts`, `employee_decrees`, `employee_dependents`, `employee_history` در هر دو DB (افزودنی).
- سرویس کامل در `payroll.py` بخش ۱۱: قراردادها، احکام (با `record_history` خودکار در سوابق)، افراد تحت تکفل (حذف مجاز)، سوابق استخدامی، `personnel_file_summary`.
- مجوزها: `payroll.view` برای خواندن، `payroll.employees.manage` برای نوشتن.
- UI ویندوز: دکمه «پرونده پرسنلی» در تب پرسنل + دیالوگ Notebook با ۴ تب + فرم افزودن.
- UI اندروید: لمس روی پرسنل → خلاصه پرونده + دیالوگ افزودن رکورد.
- تست‌ها: `tests/test_payroll_personnel.py` (۴ تست)، `mobile_app/tests/test_payroll_personnel.py` (۱ تست). mobile_app/tests = ۷۴ passed.

### باقی‌مانده
- عیدی/سنوات/حق اولاد، معافیت‌های مالیاتی، خروجی‌های بانکی/بیمه/مالیات + تسویه‌حساب، اتصال به داشبورد/مالی، فاز ۴/۵.

## ۱۴۰۴/۰۷/۲۵ — تکمیل نهایی فاز ۲ (همه ماژول‌ها)

### ماژول‌های تکمیل‌شده
- **مزایا**: `payroll_benefits` (upsert per employee+year+kind) — `calculate_eidi` (سقف ۳ ماه/کف ۱ ماه)، `calculate_seniority` (روزانه=پایه/۳۰)، `calculate_child_allowance` (فرزندان بیمه‌شده × تنظیمات)، `run_benefit_calculation`، `benefits_summary`.
- **مالیات و معافیت‌ها**: `tax_exemptions` (فعال/بازه‌دار، `employee_tax_exemption_total`) + `tax_documents` (withholding/annual، upsert روی employee+year+kind، `build_tax_document_from_slips` از فیش‌های approved/paid). معافیت‌های فعال مستقیماً در محاسبه `taxable_income` فیش لحاظ می‌شوند.
- **خروجی‌ها و تسویه**: `export_bank_file` (CSV با payroll.export)، `insurance_report`، `tax_report`، `export_tax_report_csv`، `calculate_settlement` (مانده مرخصی + عیدی/سنوات + وام باقی‌مانده + فیش‌های پرداخت‌نشده)، `save/get/list_settlements` (`employee_settlements`).

### UI
- ویندوز: در دیالوگ «پرونده پرسنلی» دکمه‌های «مزیت / معافیت مالیاتی / تسویه» + دکمه «خروجی‌های مالی» در هدر تب حقوق (فایل بانکی، گزارش بیمه، گزارش مالیات، CSV مالیات).
- اندروید: در دیالوگ پرونده پرسنلی سه نوع رکورد جدید + ردیف دکمه‌های خروجی در تب تنظیمات + `_mobile_export`.

### تست‌ها
- ویندوز: **۱۱۶ passed** | اندروید: **۷۶ passed**

### جداول جدید (همه DBها، افزودنی)
`leave_requests`, `leave_balances`, `workshops`, `contract_items`, `employee_work_assignments`, `employee_contracts`, `employee_decrees`, `employee_dependents`, `employee_history`, `payroll_benefits`, `tax_exemptions`, `tax_documents`, `employee_settlements`

## ۱۴۰۴/۰۷/۲۵ — فاز ۴/۵: امنیت، پایداری و یکپارچگی نهایی

### انجام‌شده
- **یکپارچگی مالی**: `create_payroll_run` پارامتر `project_id` گرفت؛ `finance._project_expenses` و `get_kpi` هزینه حقوق (فیش‌های approved/paid) را به تفکیک پروژه لحاظ می‌کنند؛ `get_projects_finance` فیلد `payroll_cost` برمی‌گرداند؛ ستون «حقوق» به جدول تب مالی اضافه شد؛ انتخاب پروژه در دیالوگ ایجاد دوره (ویندوز+موبایل).
- **داشبورد**: کارت «منابع انسانی و حقوق» (پرسنل فعال، دوره جاری، جمع خالص، مرخصی در انتظار، وام فعال، کارگاه) با fallback امن.
- **امنیت سرویس**: شکاف‌های `_authorize` در `leave_balance_summary`، `run_benefit_calculation`، `apply_employee_rules`، `get_settlement` (پارامتر `user`) بسته شد — همه ۱۶۴ تابع عمومی بررسی شدند.
- **Migration verify**: روی کپی DB واقعی — ۴۰→۵۱ جدول، فقط افزودنی، داده‌ها دست‌نخورده (`users=2, employees=1, payroll_runs=2, audit_log=86`).

### تست‌ها
- ویندوز: **۱۱۸ passed** | اندروید: **۷۶ passed**
- `tests/test_finance_payroll.py` (۲ تست جدید برای یکپارچگی مالی)

### Build اندروید
- buildozer لوکال نصب نیست؛ بیلد APK فقط از طریق `.github/workflows/android-build.yml` (CI) انجام می‌شود — نیازمند push (طبق قانون انجام نشد).
