# ElectroCalc Core/UI Integration Contracts

This document records the current runtime boundaries and the rules for new
work. It is not a claim that the existing UI has been fully migrated to these
boundaries.

## Production entry points

- Windows release configuration (`ElectroCalc.spec`) launches `main.py`, which
  initializes the SQLite database and opens the Tk/CustomTkinter login and
  main windows.
- `main_qt.py` is a separate PySide6 dashboard and is not included in that
  release configuration.
- Android launches `mobile_app/main.py`; screens are Kivy/KivyMD widgets.

## Windows UI to core

- Domain operations belong in `electrocalc.core.<domain>` or
  `electrocalc.auth.<domain>`. Existing public operations include project,
  report, task, customer, invoice, warehouse, backup, and session functions.
- Authenticated UI code sets the actor with
  `electrocalc.auth.security.set_actor(user)`, which accepts only a user
  carrying a live session token and matching platform. Core operations
  revalidate that session for permission checks; UI visibility checks are
  supplementary, not authorization.
- Validation failures use `ValueError`; authorization failures use
  `PermissionError`; database failures must remain explicit and must not be
  converted to success-shaped defaults.
- `security` uses a `ContextVar`. New background work must explicitly carry a
  verified principal (for example with `security.bind_context`); do not assume
  a new thread inherits it. Missing context is denied, not treated as an
  internal administrator.

## Android UI to core

- Screens belong in `mobile_app/views`. Local domain operations use
  `mobile_app/core` and `mobile_app/database.py`; connection ownership and
  transaction boundaries stay in those layers.
- Permission checks use the authenticated user and grant set, not just
  disabled controls. Online operations use `mobile_app/api.py`; local SQLite
  users are device-local and are not Windows account administration.
- Surface `ValueError`, `PermissionError`, and `ApiError` as user-visible
  failures. Network work must not block the Kivy UI thread.
- Every theme dictionary must define the full token set used by theme
  application, including `border` and `accent_soft`; partial themes leave
  stale light-theme tuples on widgets. Custom canvases that cache colors must
  expose them through a `colors` property so `apply_theme` switches redraw
  them.
- Cross-platform enum wording (for example project status) is rendered through
  UI-side label maps. Android creates `planned`/`completed` values while the
  Windows core uses `planning`/`paused`; both UIs must translate every known
  key instead of displaying the raw English identifier.
- Sync TLS configuration is operator-supplied: the Windows listener requires
  certificate and key environment variables, the Android client validates the
  platform CA or `user_data_dir/lan_sync_ca.pem`, and both reject HTTP
  addresses. UI screens must describe this contract and must not offer an
  HTTP or "skip certificate" option.

## Existing Windows/Android LAN API

Authenticated data requests use JSON and bearer sessions. Login and the
challenge fetch are pre-authentication endpoints; pairing submission requires
an authenticated Windows user session with `sync.manage`:

| Method and path | Request | Response / purpose |
|---|---|---|
| `POST /v1/login` | `username`, `password`, `device_id`, `device_name` | User, permissions, token, expiry |
| `GET /v1/me` | Bearer token | Current authenticated identity |
| `GET /v1/summary` | Bearer token | Permission-scoped summary |
| `GET /v1/delta?since=...` | Bearer token | Delta for `projects`, `reports`, and `timesheets` |
| `POST /v1/merge` | Bearer token and `{"tables": ...}` | Merge count |
| `POST /v1/logout` | Bearer token | Revoke session |
| `GET /v1/challenge` | One-time pairing challenge | Challenge and Windows device ID |
| `POST /v1/pair` | Bearer session plus PIN proof | Pairing token |

This is not a complete application API: user administration, file transfer,
all other database tables, deletion tombstones, and a durable offline queue
are not part of the current contract. LAN Sync now requires TLS 1.2 or newer.
Merge runs in a write transaction and distinguishes create permission from
edit permission: create-only grants cannot update existing records, and
approval-only grants can change approval fields but not record content.
Ordinary edit grants cannot change approval fields. A primary-key match with a
different `created_at` is rejected without replacing the existing row; the
conflict is surfaced for resolution rather than silently merged. The shared
timestamp watermark is capped at the earlier of the two query snapshot times
so writes made after either snapshot remain eligible on the next exchange.
This is a loss-prevention measure, not automatic conflict resolution; stable
cross-device record identity is still required.
Configure the Windows listener with `ELECTROCALC_SYNC_TLS_CERT` and
`ELECTROCALC_SYNC_TLS_KEY` pointing to a certificate chain and its private key;
the listener refuses to start without both. Client certificate verification
uses the platform CA bundle, or `ELECTROCALC_SYNC_CA_FILE` when an explicitly
trusted private CA is needed. The certificate must identify the address used
by the client (including the LAN IP as an IP Subject Alternative Name when
clients connect by IP). Android may load an approved CA bundle from
`user_data_dir/lan_sync_ca.pem`. HTTP endpoints are rejected; existing saved
`http://` server addresses must be replaced with their HTTPS equivalents.
Pairing tokens are rechecked against current account status and Sync grants on
each authenticated request.

## Database boundary and migration status

- Windows and Android maintain separate SQLite access layers and duplicated
  domain logic; there is no shared repository/service package.
- Windows `init_db()` now records schema version 1 only after its additive
  setup and permission bootstrap succeed, and refuses a database marked with
  a newer version. Its migration tests use temporary databases.
- Android migrations use `PRAGMA user_version` version 2. The Windows,
  Android asset, and dated backup files were inspected read-only and currently
  report version 0 with matching 26-table schemas; no real database was
  migrated by this audit.
- New UI features must not issue SQL directly. Add or use a core operation,
  enforce permissions at that operation, validate inputs there, and keep the
  UI responsible only for gathering input and rendering explicit results.

## Known conformance gap

The current UI is not yet fully behind this boundary: a source search finds
direct SQLite connection use in multiple Windows and Android view modules.
Before moving those paths, inspect each existing dirty file and preserve its
current behavior. First-admin bootstrap remains a separate empty-database-only
operation; it is not an authenticated user-management API. Permission rows
are authoritative after the existing migration has converted legacy grants;
read failures now surface instead of falling back to stale legacy values.
Security-event writes raise `AuditLogError` on persistence failure, and
authentication, permission, and account-management changes are committed
atomically with their audit rows. A unified typed service facade and remote
user-management API remain future work.
