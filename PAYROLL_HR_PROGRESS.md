# HR/Payroll Development Progress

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
