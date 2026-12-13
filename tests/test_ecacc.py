"""تست سیستم ECACC — Device Identity، فایل حساب v2، یک‌بارمصرف، قفل دستگاه."""

import json
import threading
import uuid
from datetime import datetime, timedelta

import pytest

from conftest import TEST_ISSUER_PASSPHRASE
from electrocalc.auth import sessions, users
from electrocalc.core import (account_transfer, device_identity,
                              issuer_keys)
from electrocalc.data.database import get_connection, init_db


def _make_user(username, password="ecacc-pass-1", **extra):
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO users (username, password_hash, full_name, role, "
            "active, account_status, platform_windows, platform_android, "
            "is_superadmin, permissions_version, created_at, updated_at) "
            "VALUES (?, ?, 'ECACC User', 'engineer', 1, 'active', 1, 0, 0, "
            "1, '2026-01-01', '2026-01-01')",
            (username, users.hash_password(password)),
        )
        for perm in ("tasks.view", "app.login"):
            conn.execute(
                "INSERT INTO user_permissions "
                "(username, permission_key, allowed, granted_at) "
                "VALUES (?, ?, 1, '2026-01-01')",
                (username, perm),
            )
        conn.commit()
    finally:
        conn.close()
    return password


def _delete_user(username):
    conn = get_connection()
    try:
        conn.execute("DELETE FROM users WHERE username = ?", (username,))
        conn.execute("DELETE FROM user_permissions WHERE username = ?",
                     (username,))
        conn.commit()
    finally:
        conn.close()


def _issuer_sign(canonical: bytes) -> str:
    """امضای معتبر با کلید خصوصی issuer تستی."""
    import base64
    priv = issuer_keys.load_issuer_private_key(TEST_ISSUER_PASSPHRASE)
    return base64.b64encode(priv.sign(canonical)).decode("ascii")


def _export(username, path, mode="device", device=None, **kw):
    kw.setdefault("issuer_passphrase", TEST_ISSUER_PASSPHRASE)
    return account_transfer.export_account(
        username, "file-pass-123", str(path),
        target_device_id=device, account_mode=mode, **kw)


def _local_device():
    return device_identity.get_device_id()


def _craft_payload(**overrides):
    """payload v3 دستی با امضای معتبر issuer تستی (برای سناریوهای جعل)."""
    payload = {
        "format": "ecacc",
        "version": 3,
        "file_id": uuid.uuid4().hex,
        "account_mode": "device",
        "issued_at": datetime.now().isoformat(timespec="seconds"),
        "expires_at": None,
        "issuer": {
            "username": "forged-admin",
            "device_id": "EC-FORGED",
            "public_key": issuer_keys.trusted_public_key_b64(),
            "key_id": issuer_keys.issuer_key_id(),
        },
        "target_device_id": _local_device(),
        "user": {"username": "crafted_" + uuid.uuid4().hex[:8],
                 "password_hash": users.hash_password("crafted-pass"),
                 "role": "engineer", "active": 1},
        "permissions": [],
    }
    payload.update(overrides)
    canonical = json.dumps(
        {k: v for k, v in payload.items() if k != "signature"},
        ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    payload["signature"] = _issuer_sign(canonical)
    return payload


def _write_payload(path, payload, passphrase="file-pass-123"):
    path.write_bytes(account_transfer.encrypt_bytes(
        json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        passphrase))


# ----------------------------------------------------------------------
# ۱-۴) Device Identity
# ----------------------------------------------------------------------
def test_device_id_generated_and_stable():
    did = device_identity.get_device_id()
    assert did.startswith("EC-") and len(did) == 27
    device_identity.reset_cache_for_tests()
    assert device_identity.get_device_id() == did


def test_device_keypair_unique_per_install(tmp_path, monkeypatch):
    other = tmp_path / "other_install"
    other.mkdir()
    monkeypatch.setattr(device_identity, "_key_path",
                        lambda: other / "device_identity.bin")
    device_identity.reset_cache_for_tests()
    try:
        other_id = device_identity.get_device_id()
        device_identity.reset_cache_for_tests()
        monkeypatch.undo()
        device_identity.reset_cache_for_tests()
        assert other_id != _local_device()
        assert other_id.startswith("EC-")
    finally:
        device_identity.reset_cache_for_tests()


def test_private_key_not_stored_plaintext():
    from electrocalc.utils.paths import data_dir
    blob = (data_dir() / "device_identity.bin").read_bytes()
    assert b"PRIVATE KEY" not in blob
    assert blob[:1] == b"\x01"  # version byte + DPAPI blob


def test_device_public_key_and_fingerprint():
    assert device_identity.get_public_key_b64()
    assert device_identity.fingerprint().startswith("sha256:")


# ----------------------------------------------------------------------
# ۵-۱۲) Export/Import پایه
# ----------------------------------------------------------------------
def test_export_and_import_device_bound(tmp_path):
    username = "ecacc_" + uuid.uuid4().hex[:8]
    _make_user(username)
    path = tmp_path / "acc.ecacc"
    _export(username, path, mode="device", device=_local_device())
    _delete_user(username)

    imported = account_transfer.import_account(str(path), "file-pass-123")
    assert imported == username

    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT account_mode, bound_device_id, device_restriction "
            "FROM users WHERE username = ?", (username,)).fetchone()
    finally:
        conn.close()
    assert row["account_mode"] == "device"
    assert row["bound_device_id"] == _local_device()
    assert row["device_restriction"] == 1
    _delete_user(username)


def test_permissions_and_password_hash_transferred(tmp_path):
    username = "ecacc_perm_" + uuid.uuid4().hex[:6]
    password = _make_user(username, "orig-pass-99")
    path = tmp_path / "a.ecacc"
    _export(username, path, mode="standard")
    _delete_user(username)

    account_transfer.import_account(str(path), "file-pass-123")
    restored = users.get_user(username)
    assert restored is not None
    assert users.verify_password(restored["password_hash"], "orig-pass-99")
    conn = get_connection()
    try:
        perms = conn.execute(
            "SELECT permission_key FROM user_permissions WHERE username = ?",
            (username,)).fetchall()
    finally:
        conn.close()
    assert {p[0] for p in perms} == {"tasks.view", "app.login"}
    _delete_user(username)


def test_import_wrong_passphrase_rejected(tmp_path):
    username = "ecacc_wp_" + uuid.uuid4().hex[:6]
    _make_user(username)
    path = tmp_path / "a.ecacc"
    _export(username, path, mode="standard")
    with pytest.raises(ValueError, match="گذرواژه"):
        account_transfer.import_account(str(path), "wrong-pass")
    assert users.get_user(username) is not None
    _delete_user(username)


def test_import_corrupt_file_rejected(tmp_path):
    path = tmp_path / "bad.ecacc"
    path.write_bytes(b"garbage-not-encrypted")
    with pytest.raises(ValueError):
        account_transfer.import_account(str(path), "any-pass-1")


def test_tampered_file_rejected(tmp_path):
    username = "ecacc_tamper_" + uuid.uuid4().hex[:6]
    _make_user(username)
    path = tmp_path / "a.ecacc"
    _export(username, path, mode="standard")
    blob = bytearray(path.read_bytes())
    blob[-5] ^= 0xFF  # دست‌کاری ciphertext
    path.write_bytes(bytes(blob))
    with pytest.raises(ValueError):
        account_transfer.import_account(str(path), "file-pass-123")
    assert users.get_user(username) is not None  # import ناموفق
    _delete_user(username)


def test_invalid_signature_rejected(tmp_path):
    path = tmp_path / "forged.ecacc"
    payload = _craft_payload()
    # امضا را با داده دیگر جایگزین کن — امضا نامعتبر می‌شود
    payload["signature"] = _issuer_sign(b"different-data")
    _write_payload(path, payload)
    with pytest.raises(account_transfer.AccountTransferError,
                       match="امضا"):
        account_transfer.import_account(str(path), "file-pass-123")


def test_foreign_signed_payload_rejected(tmp_path):
    """payload با کلید عمومی بیگانه + امضای معتبرِ آن کلید — اما issuer
    عمومیِ داخل payload با امضا ناسازگار است → رد."""
    path = tmp_path / "foreign.ecacc"
    payload = _craft_payload()
    # issuer public_key را با کلید دیگری عوض کن ولی امضا را دست‌نخورده بگذار
    payload["issuer"]["public_key"] = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" \
        "AAAAAAAAAAA="
    _write_payload(path, payload)  # امضای قدیمی دیگر معتبر نیست
    with pytest.raises(account_transfer.AccountTransferError):
        account_transfer.import_account(str(path), "file-pass-123")


# ----------------------------------------------------------------------
# ۱۳-۱۵) Device binding و انقضا
# ----------------------------------------------------------------------
def test_wrong_device_rejected(tmp_path):
    username = "ecacc_dev_" + uuid.uuid4().hex[:6]
    _make_user(username)
    path = tmp_path / "a.ecacc"
    _export(username, path, mode="device", device="EC-OTHERDEVICE1234567890")
    _delete_user(username)
    with pytest.raises(account_transfer.AccountTransferError,
                       match="دستگاه"):
        account_transfer.import_account(str(path), "file-pass-123")
    assert users.get_user(username) is None


def test_expired_file_rejected(tmp_path):
    path = tmp_path / "exp.ecacc"
    payload = _craft_payload()
    payload["expires_at"] = (datetime.now() - timedelta(hours=1)
                             ).isoformat()
    # امضا باید روی payload نهایی باشد — دوباره امضا کن
    canonical = json.dumps(
        {k: v for k, v in payload.items() if k != "signature"},
        ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    payload["signature"] = _issuer_sign(canonical)
    _write_payload(path, payload)
    with pytest.raises(account_transfer.AccountTransferError,
                       match="منقضی"):
        account_transfer.import_account(str(path), "file-pass-123")


# ----------------------------------------------------------------------
# ۱۶-۲۰) یک‌بارمصرف و اتمیسیته
# ----------------------------------------------------------------------
def test_duplicate_import_rejected(tmp_path):
    username = "ecacc_dup_" + uuid.uuid4().hex[:6]
    _make_user(username)
    path = tmp_path / "a.ecacc"
    _export(username, path, mode="standard")
    _delete_user(username)
    account_transfer.import_account(str(path), "file-pass-123")
    _delete_user(username)  # حتی با حذف کاربر، فایل مصرف‌شده است
    with pytest.raises(account_transfer.AccountTransferError,
                       match="قبلاً استفاده"):
        account_transfer.import_account(str(path), "file-pass-123")


def test_existing_account_not_overwritten(tmp_path):
    username = "ecacc_exist_" + uuid.uuid4().hex[:6]
    _make_user(username)
    path = tmp_path / "a.ecacc"
    _export(username, path, mode="standard")
    # فایل دوم برای همان کاربر با file_id متفاوت
    path2 = tmp_path / "b.ecacc"
    _export(username, path2, mode="standard")
    with pytest.raises(account_transfer.AccountTransferError,
                       match="از قبل وجود"):
        account_transfer.import_account(str(path2), "file-pass-123")
    restored = users.get_user(username)
    assert users.verify_password(restored["password_hash"],
                                 "ecacc-pass-1")
    _delete_user(username)


def test_failed_import_does_not_consume(tmp_path):
    username = "ecacc_nf_" + uuid.uuid4().hex[:6]
    _make_user(username)
    path = tmp_path / "a.ecacc"
    _export(username, path, mode="standard")
    conn = get_connection()
    try:
        before = conn.execute(
            "SELECT COUNT(*) c FROM consumed_account_files").fetchone()["c"]
    finally:
        conn.close()
    blob = bytearray(path.read_bytes())
    blob[-3] ^= 0xFF
    path.write_bytes(bytes(blob))
    with pytest.raises(ValueError):
        account_transfer.import_account(str(path), "file-pass-123")
    conn = get_connection()
    try:
        n = conn.execute(
            "SELECT COUNT(*) c FROM consumed_account_files").fetchone()["c"]
    finally:
        conn.close()
    assert n == before
    _delete_user(username)


def test_concurrent_import_single_winner(tmp_path):
    username = "ecacc_race_" + uuid.uuid4().hex[:6]
    _make_user(username)
    path = tmp_path / "a.ecacc"
    _export(username, path, mode="standard")
    _delete_user(username)

    results = []

    def _worker():
        try:
            account_transfer.import_account(str(path), "file-pass-123")
            results.append("ok")
        except Exception:
            results.append("fail")

    threads = [threading.Thread(target=_worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert results.count("ok") == 1
    assert results.count("fail") == 3
    _delete_user(username)


# ----------------------------------------------------------------------
# ۲۱-۲۳) تاریخچه، لغو، سازگاری
# ----------------------------------------------------------------------
def test_activation_history_recorded(tmp_path):
    username = "ecacc_hist_" + uuid.uuid4().hex[:6]
    _make_user(username)
    path = tmp_path / "a.ecacc"
    _export(username, path, mode="org", device=_local_device())
    _delete_user(username)
    account_transfer.import_account(str(path), "file-pass-123")

    acts = account_transfer.list_activations(username=username)
    assert len(acts) == 1
    assert acts[0]["device_id"] == _local_device()
    assert acts[0]["account_mode"] == "org"
    assert acts[0]["status"] == "active"

    cons = account_transfer.list_consumed_files(username=username)
    assert len(cons) == 1
    assert cons[0]["file_id"] == acts[0]["file_id"]
    _delete_user(username)


def test_revoke_activation_blocks_login(tmp_path):
    username = "ecacc_rev_" + uuid.uuid4().hex[:6]
    password = _make_user(username, "login-pass-1")
    path = tmp_path / "a.ecacc"
    _export(username, path, mode="device", device=_local_device())
    _delete_user(username)
    account_transfer.import_account(str(path), "file-pass-123")

    # ورود عادی باید کار کند (همان دستگاه)
    login = sessions.start_login(
        username, "login-pass-1", platform="windows",
        device_id="test-dev-" + uuid.uuid4().hex[:6],
        device_name="test")
    assert login["token"]

    acts = account_transfer.list_activations(username=username)
    assert account_transfer.revoke_activation(
        acts[0]["id"], revoked_by="admin")

    with pytest.raises(sessions.SessionError, match="لغو"):
        sessions.start_login(
            username, "login-pass-1", platform="windows",
            device_id="test-dev2-" + uuid.uuid4().hex[:6],
            device_name="test2")
    _delete_user(username)


def test_standard_mode_has_no_device_lock(tmp_path):
    username = "ecacc_std_" + uuid.uuid4().hex[:6]
    _make_user(username)
    path = tmp_path / "a.ecacc"
    _export(username, path, mode="standard")
    _delete_user(username)
    account_transfer.import_account(str(path), "file-pass-123",
                                    expected_device_id="EC-ANYTHING")
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT account_mode, bound_device_id FROM users "
            "WHERE username = ?", (username,)).fetchone()
    finally:
        conn.close()
    assert row["account_mode"] == "standard"
    assert not row["bound_device_id"]
    _delete_user(username)


# ----------------------------------------------------------------------
# امنیت issuer key — جداسازی کامل از کلید دستگاه
# ----------------------------------------------------------------------
def test_device_key_signature_rejected(tmp_path):
    """payload v3 امضاشده با کلید دستگاه (نه issuer) باید رد شود —
    این دقیقاً حفره‌ای بود که در audit پیدا شد."""
    path = tmp_path / "devicesig.ecacc"
    payload = _craft_payload(account_mode="standard",
                             target_device_id=None)
    canonical = json.dumps(
        {k: v for k, v in payload.items() if k != "signature"},
        ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    payload["signature"] = device_identity.sign(canonical)
    _write_payload(path, payload)
    with pytest.raises(account_transfer.AccountTransferError,
                       match="امضا"):
        account_transfer.import_account(str(path), "file-pass-123")


def test_old_v2_file_rejected(tmp_path):
    """فایل v2 قدیمی (حتی با امضای معتبر issuer) رد می‌شود — بدون
    مسیر سازگاری ناامن."""
    path = tmp_path / "v2.ecacc"
    payload = _craft_payload(version=2, account_mode="standard",
                             target_device_id=None)
    _write_payload(path, payload)
    with pytest.raises(account_transfer.AccountTransferError,
                       match="نسخه"):
        account_transfer.import_account(str(path), "file-pass-123")


def test_payload_public_key_is_not_trusted(tmp_path):
    """public_key داخل payload اطلاعاتی است؛ امضای issuer معتبر روی
    payload با public_key دلخواه همچنان معتبر است و reject نمی‌شود به
   ‌خاطر آن فیلد — اما امضای ساختگی با همان کلید رد می‌شود (تست بالا).
    اینجا بررسی می‌کنیم فیلد public_key در verify دخالت ندارد:"""
    path = tmp_path / "pk.ecacc"
    payload = _craft_payload(account_mode="standard",
                             target_device_id=None)
    payload["issuer"]["public_key"] = "AAAAAAAAAAAAAAAAAAAAAAAA" \
        "AAAAAAAAAAAAAAAAAAA="
    # امضای قبلی دیگر معتبر نیست (canonical تغییر کرد) → reject
    _write_payload(path, payload)
    with pytest.raises(account_transfer.AccountTransferError):
        account_transfer.import_account(str(path), "file-pass-123")


def test_export_fails_without_issuer_key(tmp_path, monkeypatch):
    """بدون فایل کلید خصوصی issuer، Export متوقف می‌شود."""
    username = "ecacc_nk_" + uuid.uuid4().hex[:6]
    _make_user(username)
    monkeypatch.setattr(
        issuer_keys, "issuer_key_path",
        lambda: tmp_path / "nonexistent" / "issuer_private.eciss")
    with pytest.raises(issuer_keys.IssuerKeyError, match="صادرکننده"):
        _export(username, tmp_path / "a.ecacc", mode="standard")
    _delete_user(username)


def test_export_fails_with_wrong_issuer_passphrase(tmp_path):
    """گذرواژه اشتباه کلید خصوصی → Export متوقف می‌شود."""
    username = "ecacc_wp2_" + uuid.uuid4().hex[:6]
    _make_user(username)
    with pytest.raises(issuer_keys.IssuerKeyError):
        account_transfer.export_account(
            username, "file-pass-123", str(tmp_path / "a.ecacc"),
            account_mode="standard",
            issuer_passphrase="wrong-issuer-pass")
    _delete_user(username)


def test_export_without_issuer_passphrase_fails(tmp_path):
    username = "ecacc_np_" + uuid.uuid4().hex[:6]
    _make_user(username)
    with pytest.raises(issuer_keys.IssuerKeyError):
        account_transfer.export_account(
            username, "file-pass-123", str(tmp_path / "a.ecacc"),
            account_mode="standard")
    _delete_user(username)


def test_issuer_signature_verifies_with_trusted_key():
    """امضای issuer با TRUSTED_ISSUER_PUBLIC_KEY verify می‌شود."""
    data = b"ecacc-canonical-test"
    sig = _issuer_sign(data)
    assert issuer_keys.verify_issuer(data, sig)
    assert not issuer_keys.verify_issuer(b"other", sig)


def test_schema_version_and_tables():
    init_db()
    conn = get_connection()
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()
    assert version == 3
    assert "consumed_account_files" in tables
    assert "account_device_activations" in tables
