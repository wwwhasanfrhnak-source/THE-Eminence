# Android Migration: Missing, Incomplete, and Untested Work

This report is based on the Windows menu and source code currently available.
The referenced original 30-section/1,297-line migration specification and the
previous audit report were not found in the workspace; therefore, this report
cannot certify that every original subsection has been recovered.

## Changes completed in this continuation

- Replaced the fixed project ID in report, task, timesheet, material-request,
  and expense creation with an explicit project picker.
- Added create permission checks and validation for the corresponding work
  forms; failed operations now surface an error instead of silently closing.
- Restricted work lists for users without all-record view permission to their
  own records.
- Added permission checks for timer operations and approval actions.
- Added timesheet approvals and made report/material-request/expense approvals
  reject repeated or stale pending actions.
- Implemented month event retrieval for reports, tasks, invoices, expenses,
  and timesheets, matching the Windows calendar sources.
- Added tests for calendar source aggregation and pending-only report approval.
- Updated the source-derived feature parity matrix. No feature is claimed
  complete.
- Audited `SystemPanel`: user management is mounted through `UsersPanel` and
  gates its local create/edit/permission/deactivate actions; settings, themes,
  backup, database health/VACUUM, audit, and LAN Sync now enforce their
  relevant view/manage grants in the UI and action handlers. A KivyMD
  Windows-host smoke run verified denied and granted control states.
- Added HTTP loopback tests using the real Windows handler and its real
  delta/merge service methods for login success/failure, bearer auth,
  permission denial, disconnected server, duplicate merge, timestamp
  conflict, owner scoping, and preservation of unrelated records.
- Closed anonymous LAN pairing: pairing submissions now require a named,
  active Windows account with `sync.manage`; regression tests cover anonymous,
  unauthorized, and authorized pairing.
- Replaced the Windows LAN listener's HTTP transport with TLS 1.2+ and made
  the Android client reject HTTP and validate the server certificate. The
  listener fails closed unless a certificate and private key are configured.
  Loopback TLS tests use temporary certificates; a deployed Windows/Android
  pair has not been tested.
- Rejected Sync records with unknown columns or missing/invalid timestamps on
  both Windows and Android; malformed batches roll back instead of silently
  skipping or discarding fields. The audited three-table schemas match, but
  Sync still does not cover the full database.
- The Sync screens still contain legacy wording that describes transport as
  unencrypted and do not provide CA-certificate provisioning. This UI mismatch
  is documented for the UI owner and was not changed in the core-owned work.
- Prevented Android from silently falling back to plaintext session-token
  storage when Android Keystore encryption fails. Android also refuses to
  restore legacy plaintext session files; desktop tests retain a development
  fallback. Login response validation and best-effort server-session
  revocation on storage failure are covered by tests.
- Removed the local Android database's fixed `admin/admin123` account seed so
  a fresh install can use the user-chosen first-admin bootstrap flow. Added a
  fresh-database bootstrap regression test.
- Removed the Windows fixed-password administrator seed and added a
  user-selected, one-time first-admin flow for an empty database. The database
  helper and audit record are tested; the interactive Tk dialog is not.
- Added counterparts for all 14 Windows theme palettes on Android. Six use
  `windows_*` aliases to preserve same-named Android palettes; all 14 original
  Android themes remain. A focused test checks availability, color tuples,
  and dark KivyMD variants.
- Added the Android core test suite and compile step to the repository CI,
  separate from the Windows test suite.
- Added centralized 75%–150% zoom controls. Windows supports Ctrl+Plus,
  Ctrl+Minus, Ctrl+0, Ctrl+wheel, toolbar controls, Tk/CustomTkinter scaling,
  and per-user persistence. Android scales the application viewport and
  modal dialogs, provides toolbar/settings controls, supports two-finger
  pinch, and stores each user's setting separately.
- Added four focused zoom tests to each platform suite for limits, shortcuts,
  per-user settings, viewport geometry, overflow scrolling, and touch mapping.
- Added a Windows `PRAGMA user_version` schema marker, refusal to open a
  database from a newer schema, and temporary-database tests for repeatable
  additive migration and preservation of existing user records.
- Fixed UI-only defects found in the Android static review: native dark themes
  now define `border` and `accent_soft` so the nav pill and card borders no
  longer keep light-theme tuples; the dashboard `BarChart` canvas follows theme
  switches; the theme tab shows the real theme count; the Casio result line is
  bidi-shaped; and the three longest bottom-nav labels were shortened to fit
  360dp.
- Aligned Persian project-status vocabulary across platforms: Android renders
  Windows core statuses `planning`/`paused`, and Windows renders Android's
  `planned`/`completed` labels instead of raw English keys.

## Known incomplete or missing functionality

- **Zoom visual validation:** source-level scaling covers the Windows root and
  Android viewport/dialogs. The four zoom tests per platform do not verify
  every form, chart, theme, or modal visually at all scales on actual devices.
  Windows image assets used by Tk widgets are resized in place; native Windows
  message boxes are outside the app's scaling layer. No Android emulator or
  physical-device zoom test was run.
- **Calendar:** mobile now retrieves the same five event sources as Windows,
  but lacks month navigation and selected-day detail UI.
- **Reports and tasks:** creation/listing and selected approvals exist; edit,
  delete, rejection, due-date/assignment workflows, and complete permission
  parity are not demonstrated.
- **Timesheets and timer:** source workflows exist; edit/delete, edge cases,
  background behavior, and device execution remain unverified.
- **Requests, expenses, and approvals:** some creation/listing/approval paths
  are functional in source, but delete/edit/reject and all Windows approval
  categories are not demonstrated.
- **Files/documents:** no Android file/document workflow was found.
- **Company information:** no dedicated Android company-management workflow
  was verified.
- **Projects/membership and users/roles:** UI and database logic exist, but
  complete role-by-role enforcement, Android interaction, and migration from
  real database copies have not been tested. The UsersPanel manages records
  in the Android-local SQLite database; there is no authenticated Windows
  user-management API integration, so it must not be presented as remote
  Windows account administration.
- **Calculations:** 13 mobile calculator tabs are present, but none have been
  comprehensively compared with Windows reference outputs.
- **Finance/invoices/customers:** source and some tests exist; line-item,
  editing, export, and full lifecycle parity remain unverified.
- **Warehouse:** catalog and stock transaction source/tests exist; all screen
  and authorization combinations still need runtime checks.
- **Search, notifications, profile/session, company settings, audit, and
  database health:** source exists for some areas, but parity and Android
  runtime behavior are not established.
- **PDF, Excel, CSV:** generation/share behavior on Android remains untested.
- **Backup/restore:** desktop Python tests do not establish safe Android
  storage, interrupted restore, or device recovery behavior.
- **LAN Sync:** loopback TLS tests do not establish real Windows/Android
  device-to-device exchange, interrupted transfer recovery, conflict handling,
  or deletion propagation. Tests exercise the actual Windows handler and
  delta/merge services with temporary databases; no deployed Windows
  installation or physical Android device was used. TLS requires an operator-
  configured server certificate/private key and trusted CA on clients.
  Tombstones are not part of
  the sync model. Records are matched by integer primary key and
  `updated_at`/`created_at`; different `created_at` values for an existing
  primary key are now rejected to preserve both copies instead of overwriting.
  This is fail-closed conflict detection, not automatic resolution; stable
  cross-device IDs are still needed, and same-ID/same-creation-time collisions
  remain ambiguous. Watermarks now stop at the earlier query snapshot so
  concurrent writes remain eligible for a later sync.
  Pairing now rejects missing usernames and requires an authenticated direct
  session for an active account with `sync.manage`.
- **Themes and responsive layout:** all 14 Windows palettes are available
  alongside the 14 pre-existing Android themes (28 options total). Palette
  structure is unit-tested; a desktop Kivy probe at 360×740 verified dark
  token propagation, chart re-theming, and eight fitting nav labels. Visual
  equivalence on phone/tablet hardware and real-device switching remain
  untested.
- **Release:** GitHub Actions run
  [44561747953](https://github.com/wwwhasanfrhnak-source/THE-Eminence/actions/runs/44561747953)
  built and verified a release APK and completed the account/login journey on
  an Android 30 x86_64 emulator for committed HEAD
  `5b48349281e92108e61f8eac10a4e2819e932c56`. It is not evidence for the
  uncommitted workspace changes, all feature workflows, physical-device UI,
  or real Windows/Android Sync.

## Verification evidence

- `python -m pytest mobile_app/tests -q`: **66 passed** on host Python with an
  isolated temporary working directory; this is not an Android-device test.
- `python -m pytest tests -q`: **44 passed** with
  `ELECTROCALC_DATA_DIR` pointed at an isolated temporary database.
- Focused zoom suites: **6 Windows** and **4 Android-core** tests passed,
  including viewport/scroll geometry at 75%, 100%, 125%, and 150%; no
  Android-device visual test was run.
- `compileall` for the changed auth, audit, backup, Sync, API, and secure-store
  modules: passed. A whole-tree compile is not claimed because the repository
  contains vendored/template and null-byte utility files outside this scope.
- `git diff --check`: passed; only line-ending normalization warnings were
  emitted for existing working-tree files.
- `SystemPanel` imported and constructed/refreshed under KivyMD on Windows;
  this does not count as Android UI/device validation.
- Desktop Kivy probe rendered light and dark 360×740 dashboards: dark nav pill
  `(0.114, 0.200, 0.188, 1)`, themed borders, themed chart bars, and all eight
  nav labels visible. Host rendering only, not an Android device.
- The remote Android 30 emulator tested account bootstrap, forced password
  change, rejected old credentials, relogin, restart persistence, and keyboard
  interaction. Other Android UI flows, real LAN exchange, device
  backup/restore, Android export/share, and physical-device behavior remain
  untested.
- The current Windows workstation has no local APK in `mobile_app/bin`; the
  modified Android app has not been built or installed. A Windows EXE was
  built separately outside the repository and its window was observed, but
  feature workflows and release signing were not validated. Buildozer, Java,
  adb, sdkmanager, and Gradle are not available in PATH, and the repository
  `.venv` points to a missing Python 3.14 installation. Remote Actions
  evidence does not substitute for building the modified Android worktree.
- `pip check` reports an installed-environment conflict: the undeclared
  `pylottie` package requires Pillow below 11 while the active interpreter has
  Pillow 13. The app source does not import `pylottie`; a clean dependency
  install/build has not been run to determine whether this affects the release.

## Required next work

1. Reconstruct the original 30-section/subsection list if the source
   specification or previous audit can be recovered; otherwise continue
   source-derived inventories without claiming exact-spec coverage.
2. Finish all incomplete workflows and permissions, including file management,
   company data, calendar navigation/details, editing/deleting/rejecting, and
   remaining Windows operations.
3. Decide and implement the intended authority for user administration; do
   not treat local Android user CRUD as remote Windows account management.
4. Define safe cross-device identity and conflict/deletion behavior before
   expanding LAN Sync beyond the current three-table, ID-based merge.
5. Cross-validate electrical and financial calculations with shared Windows
   fixtures.
6. Add integration tests for real Windows/Android LAN sync, backup/restore,
   exports, and role-based operations.
7. Build the modified local worktree and exercise it on an emulator and
   physical phone/tablet before marking any additional Android-runtime feature
   complete.
