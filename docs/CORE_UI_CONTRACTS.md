# ElectroCalc Core/UI Integration Contracts

This document records the current runtime boundaries and the rules for new
work. It is not a claim that the existing UI has been fully migrated to these
boundaries.

## Production entry points

- Windows release configuration (`ElectroCalc.spec`) launches `main.py`, which
  initializes the SQLite database and opens the Tk/CustomTkinter login and
  main windows.
- `main_qt.py` (experimental PySide6 dashboard) was removed from the
  repository; the Windows release is Tk/CustomTkinter only.

The project is Windows-only. The former Android app (`mobile_app/`), the LAN
sync listener/client (`electrocalc/core/lan_sync.py`,
`electrocalc/ui/tabs/sync_tab.py`), and the Android build workflows have been
removed.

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
- UI-side label maps translate stored enum keys (for example project status)
  into Persian labels; they must translate every known key instead of
  displaying the raw English identifier.

## Performance infrastructure

- `electrocalc/data/database.py` pools one SQLite connection per thread
  (`_PooledConnection`); `close()` on pooled connections is a no-op and real
  shutdown goes through `close_all_connections()`. WAL, a 64 MB page cache,
  256 MB mmap, and `busy_timeout` are configured per connection.
- `electrocalc/data/db_optimizer.py` adds read-heavy aggregation indexes
  (`CREATE INDEX IF NOT EXISTS`) during `init_db()`.
- `electrocalc/core/cache_manager.py` provides `cached_calculation` (TTL
  cache) used by the engineering calculators, plus `TTLCache` for query
  caching.
- `electrocalc/core/background_processor.py` (`BackgroundProcessor`) runs
  CPU-bound work in a `ProcessPoolExecutor` and I/O-bound work in a
  `ThreadPoolExecutor`; `MainWindow` owns one instance, polls
  `flush_callbacks()` on the Tk loop, and stops it on close.
- `electrocalc/ui/ui_perf.py` (`TabPerf`) offers debounced refresh and
  `run_db()` helpers for tabs; `electrocalc/ui/virtual_treeview.py` provides
  windowed rendering for very large trees. Both are opt-in utilities — adopt
  them per tab when profiling shows a need.

## Database boundary and migration status

- `init_db()` records `PRAGMA user_version` after its additive setup and
  permission bootstrap succeed, and refuses a database marked with a newer
  version. Its migration tests use temporary databases.
- Legacy `platform_android` / `sync_log` columns and tables remain in the
  schema for backward compatibility with existing databases; no Android
  client or sync endpoint exists anymore.
- New UI features must not issue SQL directly. Add or use a core operation,
  enforce permissions at that operation, validate inputs there, and keep the
  UI responsible only for gathering input and rendering explicit results.

## Known conformance gap

The current UI is not yet fully behind this boundary: a source search finds
direct SQLite connection use in multiple Windows view modules. Before moving
those paths, inspect each existing dirty file and preserve its current
behavior. First-admin bootstrap remains a separate empty-database-only
operation; it is not an authenticated user-management API. Permission rows
are authoritative after the existing migration has converted legacy grants;
read failures now surface instead of falling back to stale legacy values.
Security-event writes raise `AuditLogError` on persistence failure, and
authentication, permission, and account-management changes are committed
atomically with their audit rows. A unified typed service facade remains
future work.
