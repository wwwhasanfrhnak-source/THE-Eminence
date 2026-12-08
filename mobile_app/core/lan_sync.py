"""Authenticated, permission-scoped synchronization with the Windows API."""

import hashlib
from contextlib import closing
from datetime import datetime, timezone

import api
from database import SYNC_TABLES, _now, get_connection, merge_sync_delta


TABLE_ACCESS = {
    "projects": ("projects.view", "projects.edit", "created_by"),
    "reports": ("reports.view", "reports.approve", "author"),
    "timesheets": ("timesheets.view", "timesheets.approve", "username"),
}


def _local_delta(since, username, permissions):
    grants = set(permissions or ())
    payload = {"tables": {}, "generated_at": _now()}
    with closing(get_connection()) as connection:
        for table in SYNC_TABLES:
            view_permission, all_permission, owner_column = TABLE_ACCESS[table]
            if view_permission not in grants:
                payload["tables"][table] = []
                continue
            query = (
                "SELECT * FROM {} WHERE COALESCE(updated_at, created_at, '') > ?"
            ).format(table)
            parameters = [since]
            if all_permission not in grants:
                if table == "projects":
                    query += (
                        " AND (created_by = ? OR id IN ("
                        "SELECT project_id FROM project_members WHERE username = ?))"
                    )
                    parameters.extend((username, username))
                else:
                    query += " AND {} = ?".format(owner_column)
                    parameters.append(username)
            payload["tables"][table] = [
                dict(row)
                for row in connection.execute(query, parameters).fetchall()
            ]
    return payload


def _sync_key(server):
    digest = hashlib.sha256(server.encode("utf-8")).hexdigest()[:24]
    return "mobile_lan_sync_{}".format(digest)


def _sync_snapshot_watermark(local_delta, remote_delta):
    """Keep the shared cursor no later than either device's query snapshot."""
    snapshots = []
    for payload in (local_delta, remote_delta):
        value = payload.get("generated_at") if isinstance(payload, dict) else None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("زمان snapshot همگام‌سازی معتبر نیست.")
        try:
            snapshot = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("زمان snapshot همگام‌سازی معتبر نیست.") from exc
        if snapshot.tzinfo is None or snapshot.utcoffset() is None:
            raise ValueError("زمان snapshot باید timezone داشته باشد.")
        snapshots.append(snapshot.astimezone(timezone.utc))
    return min(snapshots).isoformat(timespec="microseconds")


def sync_with_lan_server(server_url, token, username, permissions):
    """Exchange permitted project, report, and timesheet deltas with Windows."""
    server = api.normalize_server(server_url)
    if not token or not username:
        raise ValueError("برای همگام‌سازی، نشست معتبر لازم است.")
    if "sync.manage" not in set(permissions or ()):
        raise PermissionError("مجوز مدیریت همگام‌سازی را ندارید.")

    setting_key = _sync_key(server)
    with closing(get_connection()) as connection:
        row = connection.execute(
            "SELECT value FROM app_settings WHERE key = ?", (setting_key,)
        ).fetchone()
        since = str(row["value"] or "") if row else ""

    remote_delta = api.delta(server, token, since)
    if not isinstance(remote_delta, dict) or not isinstance(
        remote_delta.get("tables"), dict
    ):
        raise ValueError("پاسخ همگام‌سازی سرور معتبر نیست.")

    local_delta = _local_delta(since, username, permissions)
    sent = api.merge(server, token, local_delta)
    if not isinstance(sent, dict) or "merged" not in sent:
        raise ValueError("پاسخ ثبت همگام‌سازی سرور معتبر نیست.")

    received_count = merge_sync_delta(remote_delta)
    generated_at = _sync_snapshot_watermark(local_delta, remote_delta)
    with closing(get_connection()) as connection:
        connection.execute(
            "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
            "updated_at = excluded.updated_at",
            (setting_key, generated_at, _now()),
        )
        connection.commit()

    return {
        "ok": True,
        "message": "همگام‌سازی با سرور انجام شد؛ ارسال {}، دریافت {} رکورد.".format(
            int(sent["merged"]), received_count
        ),
        "sent": int(sent["merged"]),
        "received": received_count,
        "last_sync": generated_at,
    }
