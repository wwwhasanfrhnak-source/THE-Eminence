# Android Feature Parity Matrix

**Overall status: INCOMPLETE — no 100% parity claim.** The original
30-section/1,297-line specification and the prior audit report are not present
in the workspace. This source-derived inventory is therefore a traceable
interim matrix, not a claim that the original specification has been fully
reconstructed.

The counts below cover the 25 distinct Windows menu targets, 10 calculations
embedded in the Windows calculator page, and 13 cross-cutting capabilities
(48 tracked entries total): **0 complete, 33 incomplete, 2 not implemented,
13 untested**. The build/emulator journey is now evidenced for the committed
HEAD, but it does not establish feature parity. A page is counted as
incomplete if any material workflow within it remains unverified.

The Windows menu inventory below comes from
`electrocalc/ui/main_window.py` (`_get_common_items`, `_get_admin_items`,
`_get_engineer_items`, and `_get_items`). It contains 25 distinct page targets
after duplicate settings entries are removed. A matching page name or class
does not count as parity: statuses reflect source-connected behavior and
available test evidence.

The shipped Windows entry point is `main.py` (Tkinter/CustomTkinter), matching
`ElectroCalc.spec`. The separate root-level `main_qt.py` is not included in
that build and contains sample dashboard values and generic management pages;
it is not treated as a second production Windows implementation or as evidence
of real CRUD behavior.

## Status definitions

- **Complete** — all relevant workflows implemented and verified on Android.
- **Incomplete** — some real functionality exists, but required workflows or
  parity are missing.
- **UI only** — controls or screen exist without demonstrated functional
  operations.
- **Not implemented** — no corresponding Android implementation was found.
- **Untested** — implementation may exist, but no relevant execution evidence
  is available. Runtime evidence is limited to the specific workflows named
  below; it does not establish general feature parity.

The latest public Android Release workflow run
[44561747953](https://github.com/wwwhasanfrhnak-source/THE-Eminence/actions/runs/44561747953)
completed successfully on committed HEAD `5b48349281e92108e61f8eac10a4e2819e932c56`.
It built and signed a release APK, installed it on an Android 30 x86_64
emulator, and completed the first-admin, forced-password-change, rejected-old-
password, relogin, restart-persistence, and keyboard journey. It did not test
module parity, Sync against a Windows installation, or a physical device.
Uncommitted workspace changes are not covered by that run.

## Windows menu page inventory

| # | Windows menu page | Android implementation / evidence | Status |
|---:|---|---|---|
| 1 | خانه | `views/dashboard_screen.py`; dashboard and counts exist, but no Android runtime test. | Incomplete |
| 2 | داشبورد | Dashboard summary is present; manager data and interaction parity are not verified. | Incomplete |
| 3 | عملکرد | `views/performance_screen.py`; source exists, cross-role behavior and device execution untested. | Incomplete |
| 4 | مالی پروژه | `views/finance_screen.py`; summary and finance views exist, full parity and calculations unverified. | Incomplete |
| 5 | فاکتور | Invoice workflows exist in `views/finance_screen.py`; line-item/edit/export/device coverage remains unverified. | Incomplete |
| 6 | تقویم کارگاه | `core/calendar_logic.py` now reads reports, tasks, invoices, expenses, and timesheets; Android currently has no month-navigation/day-detail equivalent. | Incomplete |
| 7 | پروژه‌ها | `views/projects_screen.py`; CRUD and membership controls exist, but complete workflow/device checks are outstanding. | Incomplete |
| 8 | گزارش‌ها | `views/work_screen.py`; project selection, creation, listing, and guarded approval exist; edit/delete/rejection and device tests are absent. | Incomplete |
| 9 | ساعات کار | Manual entry, timer, and approval source exists; edit/delete and runtime workflows are unverified. | Incomplete |
| 10 | مصالح | Warehouse/request views exist, but they do not prove parity for every Windows material workflow. | Incomplete |
| 11 | هزینه‌ها | Creation/listing and guarded approval exist in work UI; edit/delete/finance-report parity remains. | Incomplete |
| 12 | فایل‌ها | No Android file/document management panel or upload/download workflow found. | Not implemented |
| 13 | درخواست مصالح | Create/list/approval source exists; edit/delete and end-to-end testing remain. | Incomplete |
| 14 | ماشین حساب | Basic calculator source exists; outputs and parity are not validated against Windows. | Incomplete |
| 15 | ماشین حساب مهندسی | 13 calculator tabs exist in `views/calculators_screen.py`; no shared reference fixtures or Android runtime evidence. | Incomplete |
| 16 | همگام‌سازی | Android uses bearer-authenticated `/v1/delta` and `/v1/merge`; the Windows listener and Android client now require certificate-validated TLS 1.2+. Loopback tests exercise the Windows handler and delta/merge logic with temporary databases. Pairing submissions require a direct authenticated Windows session and `sync.manage`; no deployed Windows installation or physical Android device was tested. Sync still covers only three tables and lacks file/tombstone support. | Incomplete |
| 17 | انبار | Catalog and stock movement logic/tests exist; all Android screens and permission combinations remain untested. | Incomplete |
| 18 | تأییدها | Report, timesheet, material-request, and expense approvals are permission-guarded; rejection and remaining approval types are not covered. | Incomplete |
| 19 | مشتریان | Customer CRUD source exists; device flow and full reference lifecycle are unverified. | Incomplete |
| 20 | کاربران | `UsersPanel` exposes local user/role/permission CRUD and gates actions. These calls use the Android SQLite database, not authenticated Windows user-management endpoints; it does not manage Windows accounts remotely. | Incomplete |
| 21 | اطلاعات شرکت | No dedicated Android company-information workflow was verified. | Not implemented |
| 22 | پشتیبان‌گیری | Backup/restore logic has desktop Python tests; Android storage permissions and device restore are untested. | Incomplete |
| 23 | ثبت فعالیت‌ها | System log/audit source exists, but end-to-end audit parity and runtime behavior are untested. | Incomplete |
| 24 | سلامت دیتابیس | Health panel/source exists; Android runtime and repair safeguards are untested. | Incomplete |
| 25 | تنظیمات | Theme/settings source exists; Windows settings parity and device layouts are untested. | Incomplete |

## Embedded Windows calculator workflows

The Windows basic calculator source defines these ten nested calculations in
`electrocalc/ui/tabs/calculator_tab.py`. Android equivalents are present in
`views/calculators_screen.py`, but no Android-runtime calculation comparison
against Windows fixtures has been run.

| # | Windows calculation | Android evidence | Status |
|---:|---|---|---|
| C1 | قانون اهم | Ohm tab exists. | Untested |
| C2 | توان | Power tab exists. | Untested |
| C3 | افت ولتاژ | Voltage-drop tab exists. | Untested |
| C4 | جریان مجاز کابل | Cable/ampacity tab exists. | Untested |
| C5 | انتخاب فیوز | Fuse tab exists. | Untested |
| C6 | محاسبات موتور | Motor tab exists. | Untested |
| C7 | محاسبات پیشرفته موتور | Speed/pole tab exists. | Untested |
| C8 | مدار RLC | RLC tab exists. | Untested |
| C9 | تبدیل ستاره/مثلث | Star-delta tab exists. | Untested |
| C10 | تبدیل واحد | Units tab exists. | Untested |

## Cross-cutting Windows capabilities

| Capability | Android evidence | Status |
|---|---|---|
| Database schema, migrations, CRUD preservation | Android uses versioned additive migrations (schema v2); Windows now records `PRAGMA user_version=1` after its repeatable schema/bootstrap steps. Windows legacy migration/preservation tests use temporary databases; real databases remain unmodified. Full table CRUD parity is not established. | Incomplete |
| Roles, permissions, authorization | Explicit grants and tests exist. Work UI create/approval actions now enforce permissions; a complete screen/operation audit is outstanding. | Incomplete |
| Project assignment on work records | Report, task, timesheet, material-request, and expense forms now require an explicitly selected project; no form writes a hard-coded project ID. | Incomplete |
| Work calendar events | Month event queries now include five Windows sources; navigation, selected-day detail, and device test remain missing. | Incomplete |
| PDF export | ReportLab is declared; APK packaging and Android file opening/sharing have not been tested. | Untested |
| Excel export | XLSX generation has desktop tests; Android sharing/opening is untested. | Untested |
| CSV export | Source exists; Android sharing/opening is untested. | Untested |
| Backup and restore | Database backup/restore tests pass on desktop Python; Android private storage and restore interruption cases are untested. | Incomplete |
| LAN synchronization | Host tests cover authorization, approval-field protection, owner checks, primary-key collision rejection, and snapshot-bounded watermarks. Live Windows/Android transport, automatic conflict resolution, deletions, and recovery are untested. Only three tables are exchanged. | Incomplete |
| UI zoom and per-user display scale | Windows uses global Tk/CustomTkinter scaling, keyboard/wheel controls, and a user-specific preference. Android scales the root viewport and modal dialogs, offers toolbar/settings controls, and supports pinch zoom. Geometry and persistence tests run on desktop only; all-page visual checks on Windows and Android devices remain outstanding. | Incomplete |
| RTL, phone/tablet layout, and themes | All 14 Windows palettes have Android counterparts; six use `windows_*` aliases to preserve same-named Android palettes. All 14 previous Android themes remain available (28 options total). A desktop Kivy probe at 360×740 verified that dark themes now propagate `border`/`accent_soft`/nav-pill tokens, the dashboard chart redraws on theme switch, and all eight bottom-nav labels fit. On-device rendering, phone/tablet visual equivalence, and real-device switching remain untested. | Incomplete |
| Notifications, global search, profile/session actions | Source screens exist; full Windows feature and Android runtime parity has not been demonstrated. | Incomplete |
| APK build, install, startup, and emulator smoke test | Remote release APK and Android 30 emulator journey succeeded on committed HEAD; the uncommitted workspace has not been built or installed. | Incomplete |

## Database and security audit snapshot

- Read-only schema inspection covered `electrocalc.db`,
  `mobile_app/assets/electrocalc.db`, and the dated pre-permissions backup.
  Each contains 26 tables, 20 indexes, and `user_version=0`; the column lists
  matched. All three passed `PRAGMA integrity_check` and had zero foreign-key
  violations. No row contents were inspected. The Android initializer adds a
  `calendar_events` table after opening its bundled database; this
  mobile-specific table is not in the Windows schema.
- The 26 tables present in each database file are:
  `active_sessions`, `app_settings`, `audit_log`, `company`, `customers`,
  `expenses`, `files`, `invoice_items`, `invoices`, `material_requests`,
  `materials`, `messages`, `notifications`, `permissions`, `project_members`,
  `projects`, `reports`, `sync_log`, `tasks`, `timesheets`, `user_devices`,
  `user_permissions`, `user_sessions`, `users`, `warehouse`, and
  `warehouse_transactions`. Of these, Sync currently covers only `projects`,
  `reports`, and `timesheets`. The other 23 are not in the Sync contract.
  The mobile-only `calendar_events` table is created during app startup.
  Presence/schema was inspected, but data preservation and CRUD have not been
  validated for every table.
- The schema declares only invoice/customer, invoice/project, and invoice
  item/invoice foreign-key relations; most project/work/inventory relations
  are not enforced by SQLite constraints. The inspected database files remain
  at `user_version=0` because they were opened read-only; Windows startup now
  records schema version 1 after successful idempotent setup, while Android
  migrations use version 2.
- Android account administration is local to its SQLite database; it is not
  Windows account administration. The LAN service exchanges only
  `projects`, `reports`, and `timesheets`; it has no file transfer, tombstones,
  durable offline mutation queue, or stable cross-device record identity.
  LAN transport now rejects HTTP and requires certificate-validated TLS.
  Pairing submissions require a named, active Windows account with
  `sync.manage`; anonymous pairing is rejected. Incoming rows
  must match the allowlisted table schema and contain a string timestamp;
  malformed batches roll back atomically. Android session tokens use
  AES-GCM with an Android
  Keystore key; login fails closed if encryption cannot be persisted, and
  Android does not restore legacy plaintext session files. This does not
  encrypt the network transport.
- This continuation removed fixed `admin/admin123` startup accounts from both
  Windows and Android. A user-selected first Windows administrator is now
  created only if the database contains no users, under a write transaction;
  Android uses its existing first-run flow. Backend bootstrap tests pass, but
  the new Windows setup dialog has not been exercised interactively.
- Source comparison found 14 Windows and 14 original Android themes, with
  only six shared and different color values for those shared names. Android
  now has 14 Windows palette variants (six namespaced aliases) alongside the
  unchanged 14 original themes, for 28 options; identifier/color-shape tests
  pass, but actual Android rendering is untested.

## Payroll module parity (desktop vs Android)

Payroll was added after the original 48-entry inventory. Both platforms call
the same engine in `electrocalc/core/payroll.py`; the Android wrapper
`core/payroll.py` only re-exports it, so calculations, validation, permissions,
period locking, and audit writes are shared rather than duplicated. The full
`PayrollPanel` (`views/payroll_screen.py`) is embedded as the payroll tab inside
`views/finance_screen.py`, replacing the earlier read-only summary card.

| Capability | Desktop (Tkinter) | Android (KivyMD) | Status |
|---|---|---|---|
| Employee records + phone/contract fields | `payroll_tab.py` employee CRUD with `payroll.employees.manage` | `views/payroll_screen.py` employee create/list with same service permission | Complete (source); device rendering untested |
| Employee salary history | `record_employee_salary_change` / `get_employee_salary_history` service writes `employee_salary_history`; `calculate_payroll_slip_values` applies the latest effective snapshot. No dedicated desktop history dialog is exposed yet. | Same engine functions are re-exported by `core.payroll`; no dedicated history dialog is exposed yet. | Incomplete: service parity exists, UI/history browsing is not implemented on either platform |
| Tax/insurance configuration | Config tab, explicit admin entry, no invented rates | Config tab, explicit admin entry, same validation | Complete (source); device rendering untested |
| Configurable payroll rules and formulas | `payroll_rules` CRUD, safe AST formula evaluation, fixed/percentage/bracket types, target/date windows, and slip-time application | Rules tab lists/creates rules through the same service; formula safety is shared | Complete (service + desktop tests); Android rule dialog device flow untested |
| Attendance and shifts | `attendance_records` and `shifts` CRUD; Jalali payroll periods are converted to Gregorian `work_date` ranges before slip calculation | Attendance and shift tabs list/create records through the same service | Complete (service + desktop/mobile tests); Android device flow untested |
| Tax brackets and slip calculation | `calculate_tax` + `calculate_payroll_slip_values` | Same engine via `core.payroll` | Complete (desktop tests; Android core shares code) |
| Pay periods, draft/approved/paid locking | Create, edit slips, approve, pay, delete-draft only | Create run, add/edit slips, approve, pay, delete-draft, list runs/slips | Complete (source); device flow untested |
| Independent permissions | view / employees.manage / rules.manage / attendance.manage / create / edit / calculate / approve / unlock / pay / delete / settings / export | Same service-layer checks; buttons hidden by permission | Complete (desktop service tests + mobile service test) |
| Payslip PDF + Excel export | ReportLab/OpenPyXL with bundled Vazirmatn font and configured insurance rates | PDF per slip and Excel per run call the same exporters | Partial: Android file opening/sharing untested |
| Payment records and management summary | `list_payment_records`, `payroll_summary` | Run status list and totals | Complete (source) |
| Audit logging | `employee_*`, `payroll_config_save`, `payroll_slip_save`, `payroll_run_*` | Same engine | Complete (desktop tests) |

## Priority gaps

1. **Users and permissions:** connect user administration to the authenticated
   Windows authority or explicitly constrain it to local-only accounts; verify
   every mutation and role against the server.
2. **Projects and sync:** define stable cross-device record identity and
   deletion/tombstone semantics. A differing `created_at` for a reused
   primary key now stops Sync rather than overwriting either record, but this
   requires manual resolution and same-ID/same-creation-time collisions remain
   ambiguous; only three tables are exchanged.
3. **Calendar and tasks:** implement calendar month navigation/day detail and
   task edit/delete/status workflows with permission tests.
4. **Reports and approvals:** complete edit/delete/reject paths and all
   supported approval types; test permissions at both UI and data boundaries.
5. **Warehouse and finance:** finish workflow parity, reports, invoice items,
   validation, and role-based access.
6. **Release validation:** build, install, and exercise the APK on Android.

## Verification snapshot

- `python -m pytest mobile_app/tests -q`: **70 passed** on host Python; these
  are not Android runtime tests. HTTPS coverage includes a trusted loopback
  certificate and rejection of an untrusted certificate by both clients.
  Payroll service parity is covered by `test_payroll_services.py` against a
  temporary mobile database.
- `python -m pytest tests -q`: **81 passed, 1 skipped** (Windows/desktop suite
  with an isolated temporary database), including payroll calculation, rules,
  attendance/shifts, salary history, permissions, period locking, exports,
  migrations, and a Tkinter Payroll-tab smoke test.
- Windows migration tests use temporary databases and verify repeatable
  initialization, preservation of an existing user/password hash, and refusal
  to modify a database with a newer schema version.
- Focused zoom tests: **6 Windows** and **4 Android-core** tests passed.
  Android viewport geometry and scroll overflow were checked at 75%, 100%,
  125%, and 150%; this is not Android-device visual validation.
- Desktop Kivy probe (`wa_build/ui_audit/probe_mobile_theme.py`) rendered the
  dashboard at 360×740 in light and dark themes: dark nav pill resolved to
  `(0.114, 0.200, 0.188, 1)` with matching card borders, the record-
  distribution chart drew with theme colors, and eight bottom-nav labels fit
  without horizontal scroll. This is desktop-host rendering, not Android
  device evidence.
- Targeted `compileall` for changed modules passed. Whole-tree compilation
  is not claimed: unrelated vendored templates and files containing null
  bytes fail Python compilation.
- `git diff --check`: passed; Git emitted only line-ending normalization
  warnings for existing working-tree files.
- The local CI workflow now schedules the Windows suite and Android core suite
  as separate test steps. The Android Python suite is still not an Android
  runtime test.
- `SystemPanel` imported and constructed/refreshed under a KivyMD app
  lifecycle on Windows; this is a desktop UI smoke test, not Android device
  evidence.
- The remote APK/emulator journey above is real Android runtime evidence for
  account setup/login only. The local modified workspace has no APK under
  `mobile_app/bin`; the modified Android app has not been built or installed.
  A local Windows executable was built separately at
  `ElectroCalc-windows-build/ElectroCalc.exe` outside the repository and its
  application window was observed after launch. No feature workflow or
  release-signing validation was completed; interaction stopped after a user
  interruption, so the window was left untouched. Real Windows
  credentials/device Sync, Android export/restore, physical LAN exchange, and
  phone/tablet UI tests: **not run**.
- APK build blockers observed: `buildozer`, Java/Javac, adb, sdkmanager,
  Gradle, and Docker are not on PATH; WSL is installed but has no Linux
  distribution (`wsl --list --quiet` exits 1); Android SDK environment
  variables are unset; the SDK directory has platform `android-37` and
  Build Tools `36.0.0` only, with no installed NDK directory. The configured
  build requests API 34, NDK 25b, and python-for-android `v2024.01.21`.

Do not upgrade any row to **Complete** without Android runtime evidence and
tests covering the corresponding Windows workflow.
