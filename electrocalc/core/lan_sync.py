"""Authenticated table-level synchronization over TLS on a local network.

The TLS server binds to ``0.0.0.0`` and therefore accepts connections from
every active adapter without opening one socket per interface.  Discovery is
different: a packet sent to the limited broadcast address is emitted through
only one adapter on Windows, so this module also sends the request to each
interface's directed broadcast address and merges the replies.
"""

import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import NamedTuple, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

from electrocalc.config import constants as C
from electrocalc.data.database import get_connection
from electrocalc.utils.paths import data_dir, ensure_dir

DISCOVERY_PORT = 50000
HTTPS_PORT = 8443
TLS_CERT_ENV = "ELECTROCALC_SYNC_TLS_CERT"
TLS_KEY_ENV = "ELECTROCALC_SYNC_TLS_KEY"
TLS_CA_ENV = "ELECTROCALC_SYNC_CA_FILE"
DISCOVERY_REQUEST = "THE_EMINENCE_LAN_SYNC_DISCOVER_V1"
TABLES = (
    "projects", "reports", "timesheets",
    "employees", "payroll_configs", "payroll_runs", "payroll_slips",
)
MAX_BODY_SIZE = 8 * 1024 * 1024
MAX_PENDING_CHALLENGES = 256
PAIR_WINDOW_SECONDS = 60
SESSION_SECONDS = 8 * 60 * 60
INVITE_CODE_TTL = 15 * 60
JOIN_REQUEST_TTL = 30 * 60
INVITE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def _server_tls_context():
    cert_file = os.environ.get(TLS_CERT_ENV, "").strip()
    key_file = os.environ.get(TLS_KEY_ENV, "").strip()
    if not cert_file or not key_file:
        raise RuntimeError(
            "LAN Sync امن نیازمند گواهی TLS است؛ متغیرهای "
            f"{TLS_CERT_ENV} و {TLS_KEY_ENV} را تنظیم کنید."
        )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certfile=cert_file, keyfile=key_file)
    return context


def _client_tls_context():
    ca_file = os.environ.get(TLS_CA_ENV, "").strip()
    if ca_file:
        context = ssl.create_default_context(cafile=ca_file)
    else:
        try:
            import certifi

            context = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context

# دسترسی هر جدول در تبادل داده: (مجوز مشاهده، مجوز مشاهده همه، ستون مالک)
TABLE_ACCESS = {
    "projects": ("projects.view", "projects.edit", "created_by"),
    "reports": ("reports.view", "reports.approve", "author"),
    "timesheets": ("timesheets.view", "timesheets.approve", "username"),
    "employees": ("payroll.view", "payroll.employees.manage", None),
    "payroll_configs": ("payroll.view", "payroll.settings", None),
    "payroll_runs": ("payroll.view", "payroll.calculate", "created_by"),
    "payroll_slips": ("payroll.view", "payroll.calculate", None),
}
TABLE_WRITE_ACCESS = {
    "projects": ("projects.create", "projects.edit"),
    "reports": ("reports.create", "reports.edit"),
    "timesheets": ("timesheets.create", "timesheets.edit"),
    "employees": ("payroll.employees.manage", "payroll.employees.manage"),
    "payroll_configs": ("payroll.settings", "payroll.settings"),
    "payroll_runs": ("payroll.calculate", "payroll.approve"),
    "payroll_slips": ("payroll.calculate", "payroll.approve"),
}
APPROVAL_FIELDS = {
    "reports": ("status", "approved_by", "approved_at"),
    "timesheets": ("status", "approved_by", "approved_at"),
    "payroll_runs": ("status", "approved_by", "approved_at", "paid_at", "payment_ref"),
    "payroll_slips": ("status", "payment_date", "payment_ref"),
}

# شمارش‌های خلاصه نسخه موبایل: (مجوز مشاهده، مجوز مشاهده همه)
SUMMARY_ACCESS = {
    "projects": ("projects.view", "projects.edit"),
    "invoices": ("invoices.view", "invoices.edit"),
    "tasks": ("tasks.view", "tasks.edit"),
    "reports": ("reports.view", "reports.approve"),
    "timesheets": ("timesheets.view", "timesheets.approve"),
    "materials": ("materials.view", "materials.approve"),
}

_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_LIMITED_BROADCAST = "255.255.255.255"


class InterfaceAddress(NamedTuple):
    name: str
    ip: str
    netmask: Optional[str] = None


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sync_snapshot_watermark(local_delta, remote_delta):
    """Return the earliest snapshot boundary so later writes remain pending."""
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


def _valid_ipv4(value):
    try:
        address = ipaddress.IPv4Address(str(value))
    except (ipaddress.AddressValueError, ValueError):
        return False
    return not (
        address.is_unspecified
        or address.is_multicast
        or address.is_loopback
        or address == ipaddress.IPv4Address(_LIMITED_BROADCAST)
    )


def _is_netmask(value):
    try:
        network = ipaddress.IPv4Network(f"0.0.0.0/{value}")
    except (ipaddress.NetmaskValueError, ValueError):
        return False
    return network.netmask == ipaddress.IPv4Address(value)


def _primary_ip():
    """آدرس خروجی پیش‌فرض؛ فقط برای مرتب‌سازی و نمایش اولیه."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 80))
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


def _psutil_addresses():
    """اختیاری: اگر psutil نصب باشد، نام و ماسک هر آداپتور را دقیق می‌دهد."""
    try:
        import psutil  # type: ignore
    except Exception:
        return []

    result = []
    try:
        for name, addresses in psutil.net_if_addrs().items():
            for address in addresses:
                family = getattr(address, "family", None)
                if family != socket.AF_INET:
                    continue
                ip = str(getattr(address, "address", "") or "")
                if not _valid_ipv4(ip):
                    continue
                netmask = getattr(address, "netmask", None)
                if netmask and not _is_netmask(netmask):
                    netmask = None
                result.append(InterfaceAddress(str(name), ip, netmask))
    except Exception:
        return []
    return result


def _ipconfig_addresses():
    """استخراج IPv4/Subnet Mask از خروجی ipconfig ویندوز (بدون وابستگی)."""
    if os.name != "nt":
        return []
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        completed = subprocess.run(
            ["ipconfig"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=6,
            creationflags=flags,
        )
        raw = completed.stdout or b""
        try:
            text = raw.decode("mbcs", errors="ignore")
        except LookupError:
            text = raw.decode("utf-8", errors="ignore")
    except Exception:
        return []

    tokens = []
    current_name = ""
    for line in text.splitlines():
        stripped = line.strip()
        found = _IPV4_RE.findall(line)
        if not found:
            if stripped.endswith(":") and len(stripped) > 1:
                current_name = stripped[:-1].strip()
            continue
        for value in found:
            tokens.append((current_name, value))

    result = []
    for index in range(len(tokens) - 1):
        name, ip = tokens[index]
        next_value = tokens[index + 1][1]
        if not _valid_ipv4(ip) or _is_netmask(ip):
            continue
        if not _is_netmask(next_value):
            continue
        result.append(InterfaceAddress(name or "شبکه", ip, next_value))
    return result


def _getaddrinfo_addresses():
    result = []
    try:
        infos = socket.getaddrinfo(
            socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM
        )
    except OSError:
        return result
    for info in infos:
        try:
            ip = info[4][0]
        except (IndexError, TypeError):
            continue
        if _valid_ipv4(ip):
            result.append(InterfaceAddress("", ip, None))
    return result


def _interface_addresses():
    """همه IPv4های فعال، بدون تکراری، با آدرس اصلی در ابتدا."""
    candidates = _psutil_addresses()
    if not candidates:
        candidates = _ipconfig_addresses()
    if not candidates:
        candidates = _getaddrinfo_addresses()

    primary = _primary_ip()
    if _valid_ipv4(primary) and not any(item.ip == primary for item in candidates):
        if not candidates:
            candidates.append(InterfaceAddress("", primary, None))

    merged = {}
    order = []
    for item in candidates:
        if item.ip not in merged:
            merged[item.ip] = item
            order.append(item.ip)
        elif item.netmask and not merged[item.ip].netmask:
            previous = merged[item.ip]
            merged[item.ip] = InterfaceAddress(
                previous.name or item.name, previous.ip, item.netmask
            )

    if not merged:
        if primary:
            merged[primary] = InterfaceAddress("", primary, None)
            order.append(primary)
        else:
            merged["127.0.0.1"] = InterfaceAddress(
                "Loopback", "127.0.0.1", "255.0.0.0"
            )
            order.append("127.0.0.1")

    if primary in merged:
        order = [primary] + [ip for ip in order if ip != primary]
    return [merged[ip] for ip in order]


def _directed_broadcast(ip, netmask):
    if not netmask:
        return None
    try:
        interface = ipaddress.IPv4Interface(f"{ip}/{netmask}")
    except (ipaddress.AddressValueError, ipaddress.NetmaskValueError, ValueError):
        return None
    broadcast = interface.network.broadcast_address
    value = str(broadcast)
    if value in (_LIMITED_BROADCAST, ip, "0.0.0.0"):
        return None
    return value


def _same_subnet(ip, interface):
    if not interface.netmask:
        return False
    try:
        network = ipaddress.IPv4Network(
            f"{interface.ip}/{interface.netmask}", strict=False
        )
        return ipaddress.IPv4Address(ip) in network
    except (ipaddress.AddressValueError, ipaddress.NetmaskValueError, ValueError):
        return False


def _prefer_peer_ip(candidate, current, interfaces):
    if candidate == current:
        return False
    candidate_local = any(_same_subnet(candidate, item) for item in interfaces)
    current_local = any(_same_subnet(current, item) for item in interfaces)
    if candidate_local != current_local:
        return candidate_local
    try:
        candidate_link = ipaddress.IPv4Address(candidate).is_link_local
        current_link = ipaddress.IPv4Address(current).is_link_local
    except ValueError:
        return False
    if candidate_link != current_link:
        return not candidate_link
    return False


def _local_ip():
    return _primary_ip()


def _device_id():
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT value FROM app_settings WHERE key = ?",
            ("lan_sync_device_id",),
        )
        row = cursor.fetchone()
        if row:
            return row["value"]
        value = str(uuid.uuid4())
        cursor.execute(
            "INSERT OR IGNORE INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)",
            ("lan_sync_device_id", value, _utc_now()),
        )
        connection.commit()
        cursor.execute(
            "SELECT value FROM app_settings WHERE key = ?",
            ("lan_sync_device_id",),
        )
        return cursor.fetchone()["value"]
    finally:
        connection.close()


def _make_handler(service):
    class SyncRequestHandler(BaseHTTPRequestHandler):
        server_version = "EminenceSync/1"

        def log_message(self, _format, *_args):
            return

        def _send_json(self, status, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path, content_type="application/octet-stream"):
            try:
                with open(path, "rb") as handle:
                    body = handle.read()
            except OSError:
                self._send_json(500, {"error": "فایل در دسترس نیست."})
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise ValueError("طول درخواست نامعتبر است.") from None
            if length <= 0 or length > MAX_BODY_SIZE:
                raise ValueError("اندازه درخواست نامعتبر است.")
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("JSON درخواست معتبر نیست.") from exc
            if not isinstance(payload, dict):
                raise ValueError("بدنه درخواست باید یک شیء JSON باشد.")
            return payload

        def _bearer(self):
            scheme, _, token = self.headers.get("Authorization", "").partition(" ")
            if scheme.lower() != "bearer" or not token:
                return None
            return token

        def _identity(self):
            """هویت درخواست؛ در خطا پاسخ 401/403 ارسال و None برمی‌گردد."""
            from electrocalc.auth.sessions import SessionError
            token = self._bearer()
            if not token:
                self._send_json(401, {"error": "احراز هویت لازم است."})
                return None
            try:
                return service.resolve_token(token)
            except SessionError as exc:
                self._send_json(401, {"error": str(exc)})
                return None

        def do_GET(self):
            route = urlparse(self.path)
            if route.path == "/v1/info":
                self._send_json(200, service.local_info(include_pin=False))
                return
            if route.path == "/v1/challenge":
                self._send_json(200, {
                    "challenge": service.create_challenge(),
                    "device_id": service.device_id,
                })
                return
            if route.path in ("/v1/join_status", "/v1/join_data"):
                # بدون نشست کاربر — فقط request_id + status_token
                query = parse_qs(route.query)
                try:
                    if route.path == "/v1/join_status":
                        self._send_json(200, service.join_status(
                            query.get("request_id", [""])[0],
                            query.get("token", [""])[0],
                        ))
                    else:
                        self._send_json(200, service.join_data(
                            query.get("request_id", [""])[0],
                            query.get("token", [""])[0],
                        ))
                except PermissionError as exc:
                    self._send_json(403, {"error": str(exc)})
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                return
            if route.path == "/v1/update":
                identity = self._identity()
                if identity is None:
                    return
                try:
                    package = service.update_package(identity)
                    self._send_file(package, "application/zip")
                except PermissionError as exc:
                    self._send_json(403, {"error": str(exc)})
                except Exception:
                    self._send_json(
                        500, {"error": "ساخت بسته به‌روزرسانی ناموفق بود."}
                    )
                return
            if route.path in ("/v1/delta", "/v1/me", "/v1/summary"):
                identity = self._identity()
                if identity is None:
                    return
                try:
                    if route.path == "/v1/me":
                        self._send_json(200, service.identity_payload(identity))
                        return
                    if route.path == "/v1/summary":
                        self._send_json(
                            200, service.mobile_summary(identity["username"])
                        )
                        return
                    query = parse_qs(route.query)
                    since = query.get("since", [""])[0]
                    self._send_json(
                        200,
                        service.export_delta(since, identity["username"]),
                    )
                except PermissionError as exc:
                    self._send_json(403, {"error": str(exc)})
                return
            self._send_json(404, {"error": "مسیر درخواست پیدا نشد."})

        def do_POST(self):
            route = urlparse(self.path)
            try:
                payload = self._read_json()
                if route.path == "/v1/login":
                    self._send_json(
                        200,
                        service.login_mobile(
                            payload, ip_address=self.client_address[0]
                        ),
                    )
                    return
                if route.path == "/v1/pair":
                    identity = self._identity()
                    if identity is None:
                        return
                    if identity.get("kind") != "user":
                        self._send_json(
                            403, {"error": "جفت‌سازی به نشست ورود مستقیم نیاز دارد."}
                        )
                        return
                    token = service.verify_pairing(
                        payload, authenticated_username=identity["username"]
                    )
                    self._send_json(200, {"token": token})
                    return
                if route.path == "/v1/logout":
                    token = self._bearer()
                    if not token:
                        self._send_json(401, {"error": "احراز هویت لازم است."})
                        return
                    service.logout_token(token)
                    self._send_json(200, {"ok": True})
                    return
                if route.path == "/v1/join_request":
                    self._send_json(
                        200,
                        service.join_request(
                            payload, ip_address=self.client_address[0]
                        ),
                    )
                    return
                if route.path == "/v1/join_status":
                    query = parse_qs(route.query)
                    self._send_json(200, service.join_status(
                        query.get("request_id", [""])[0],
                        query.get("token", [""])[0],
                    ))
                    return
                if route.path == "/v1/join_data":
                    query = parse_qs(route.query)
                    self._send_json(200, service.join_data(
                        query.get("request_id", [""])[0],
                        query.get("token", [""])[0],
                    ))
                    return
                if route.path == "/v1/merge":
                    identity = self._identity()
                    if identity is None:
                        return
                    self._send_json(200, {
                        "merged": service.merge_delta(
                            payload, identity["username"]
                        ),
                    })
                    return
                self._send_json(404, {"error": "مسیر درخواست پیدا نشد."})
            except PermissionError as exc:
                from electrocalc.auth.sessions import SessionError
                status = 401 if isinstance(exc, SessionError) else 403
                self._send_json(status, {"error": str(exc)})
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception:
                # جزئیات داخلی/دیتابیس هرگز به کلاینت شبکه ارسال نمی‌شود.
                self._send_json(500, {"error": "خطای داخلی سرور همگام‌سازی."})

    return SyncRequestHandler


class LanSyncService:
    """LAN discovery, PIN pairing, and allowlisted table delta exchange."""

    def __init__(self):
        self.device_id = _device_id()
        self.hostname = socket.gethostname()
        self.interfaces = _interface_addresses()
        self.ips = [item.ip for item in self.interfaces]
        self.ip = self.ips[0] if self.ips else "127.0.0.1"
        self.port = HTTPS_PORT
        self.pin = self._new_pin()
        self._server = None
        self._server_thread = None
        self._discovery_socket = None
        self._discovery_thread = None
        self._stopping = threading.Event()
        self._lock = threading.RLock()
        self._challenges = {}
        self._sessions = {}
        self._invite_codes = {}
        self._join_requests = {}

    @staticmethod
    def _new_pin():
        return f"{secrets.randbelow(1_000_000):06d}"

    def refresh_network(self):
        """بازخوانی آدرس‌ها؛ کاربر ممکن است هات‌اسپات را بعد از شروع روشن کند."""
        self.interfaces = _interface_addresses()
        self.ips = [item.ip for item in self.interfaces]
        if self.ips:
            self.ip = self.ips[0]
        return self.local_info()

    def local_info(self, include_pin=True):
        info = {
            "device_id": self.device_id,
            "hostname": self.hostname,
            "ip": self.ip,
            "ips": list(self.ips),
            "interfaces": [
                {"name": item.name, "ip": item.ip, "netmask": item.netmask}
                for item in self.interfaces
            ],
            "port": self.port,
            "version": C.APP_VERSION,
        }
        if include_pin:
            info["pin"] = self.pin
        return info

    def start(self):
        self._ensure_sync_timestamps()
        self._stopping.clear()
        if self._server is None:
            tls_context = _server_tls_context()
            try:
                self._server = ThreadingHTTPServer(
                    ("0.0.0.0", self.port), _make_handler(self),
                )
            except OSError as exc:
                if exc.errno not in (98, 10048):
                    raise
                self._server = ThreadingHTTPServer(
                    ("0.0.0.0", 0), _make_handler(self),
                )
                self.port = self._server.server_address[1]
            self._server.socket = tls_context.wrap_socket(
                self._server.socket, server_side=True
            )
            self._server.daemon_threads = True
            self._server_thread = threading.Thread(
                target=self._server.serve_forever,
                name="EminenceSyncHTTP",
                daemon=True,
            )
            self._server_thread.start()
        if self._discovery_socket is None:
            try:
                discovery_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                discovery_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                discovery_socket.bind(("", DISCOVERY_PORT))
                discovery_socket.settimeout(1.0)
                self._discovery_socket = discovery_socket
                self._discovery_thread = threading.Thread(
                    target=self._serve_discovery,
                    name="EminenceSyncDiscovery",
                    daemon=True,
                )
                self._discovery_thread.start()
            except OSError:
                self._discovery_socket = None
        self.refresh_network()
        return self.local_info()

    @staticmethod
    def _ensure_sync_timestamps():
        connection = get_connection()
        try:
            cursor = connection.cursor()
            for table in TABLES:
                columns = {
                    row[1] for row in cursor.execute(f"PRAGMA table_info({table})")
                }
                if not columns:
                    continue
                if "updated_at" not in columns:
                    cursor.execute(f"ALTER TABLE {table} ADD COLUMN updated_at TEXT")
                cursor.execute(
                    f"UPDATE {table} SET updated_at = COALESCE(updated_at, created_at, CURRENT_TIMESTAMP)"
                )
                cursor.execute(
                    f"""
                    CREATE TRIGGER IF NOT EXISTS trg_{table}_sync_insert
                    AFTER INSERT ON {table}
                    WHEN NEW.updated_at IS NULL
                    BEGIN
                        UPDATE {table}
                        SET updated_at = COALESCE(NEW.created_at, CURRENT_TIMESTAMP)
                        WHERE id = NEW.id;
                    END
                    """
                )
                cursor.execute(
                    f"""
                    CREATE TRIGGER IF NOT EXISTS trg_{table}_sync_update
                    AFTER UPDATE ON {table}
                    WHEN NEW.updated_at IS OLD.updated_at
                    BEGIN
                        UPDATE {table}
                        SET updated_at = strftime('%Y-%m-%dT%H:%M:%f+00:00', 'now')
                        WHERE id = NEW.id;
                    END
                    """
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def stop(self):
        self._stopping.set()
        if self._server is not None:
            try:
                self._server.shutdown()
            except Exception:
                pass
            try:
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        if self._discovery_socket is not None:
            try:
                self._discovery_socket.close()
            except Exception:
                pass
            self._discovery_socket = None
        with self._lock:
            self._sessions.clear()
            self._challenges.clear()

    def rotate_pin(self):
        with self._lock:
            self.pin = self._new_pin()
            self._sessions.clear()
            self._challenges.clear()
        return self.local_info()

    def _serve_discovery(self):
        sock = self._discovery_socket
        while not self._stopping.is_set() and sock is not None:
            try:
                packet, address = sock.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                if packet.decode("utf-8", errors="ignore") != DISCOVERY_REQUEST:
                    continue
                response = json.dumps({
                    "device_id": self.device_id,
                    "hostname": self.hostname,
                    "port": self.port,
                    "version": C.APP_VERSION,
                }).encode("utf-8")
                sock.sendto(response, address)
            except (OSError, ValueError):
                continue

    def _broadcast_targets(self):
        targets = [_LIMITED_BROADCAST]
        for interface in self.interfaces:
            if interface.ip.startswith("127."):
                continue
            broadcast = _directed_broadcast(interface.ip, interface.netmask)
            if broadcast and broadcast not in targets:
                targets.append(broadcast)
        return targets

    def discover_peers(self, timeout=2.5):
        peers = {}
        discovery = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            discovery.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            discovery.settimeout(0.2)
            discovery.bind(("", 0))
            payload = DISCOVERY_REQUEST.encode("utf-8")
            for target in self._broadcast_targets():
                try:
                    discovery.sendto(payload, (target, DISCOVERY_PORT))
                except OSError:
                    # ویندوز برای برخی آداپتورها (مثلاً هات‌اسپات غیرفعال)
                    # اجازه ارسال به broadcast جهت‌دار نمی‌دهد؛ بقیه تلاش می‌شوند.
                    continue

            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                try:
                    response, address = discovery.recvfrom(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                try:
                    peer = json.loads(response.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                if not isinstance(peer, dict):
                    continue
                peer_id = str(peer.get("device_id") or "")
                hostname = str(peer.get("hostname") or "")
                if not peer_id or not hostname or peer_id == self.device_id:
                    continue
                try:
                    port = int(peer.get("port", HTTPS_PORT))
                except (TypeError, ValueError):
                    continue
                if not 1 <= port <= 65535:
                    continue
                source_ip = address[0]
                if not _valid_ipv4(source_ip):
                    continue

                existing = peers.get(peer_id)
                if existing is None:
                    peers[peer_id] = {
                        "device_id": peer_id,
                        "hostname": hostname,
                        "port": port,
                        "ip": source_ip,
                        "ips": [source_ip],
                        "version": str(peer.get("version") or ""),
                    }
                else:
                    if source_ip not in existing["ips"]:
                        existing["ips"].append(source_ip)
                    if _prefer_peer_ip(
                        source_ip, existing["ip"], self.interfaces
                    ):
                        existing["ip"] = source_ip
        finally:
            discovery.close()
        return list(peers.values())

    def create_challenge(self):
        challenge = secrets.token_hex(24)
        with self._lock:
            now = time.monotonic()
            self._challenges = {
                key: created for key, created in self._challenges.items()
                if now - created < PAIR_WINDOW_SECONDS
            }
            # سقف چالش‌های در انتظار، برای جلوگیری از مصرف حافظه با
            # درخواست‌های بی‌پایانِ بدون احراز هویت.
            if len(self._challenges) >= MAX_PENDING_CHALLENGES:
                oldest = min(self._challenges, key=self._challenges.get)
                self._challenges.pop(oldest, None)
            self._challenges[challenge] = now
        return challenge

    def verify_pairing(self, payload, authenticated_username=None):
        if not isinstance(payload, dict):
            raise ValueError("ساختار جفت‌سازی معتبر نیست.")
        if not authenticated_username:
            raise PermissionError(
                "برای جفت‌سازی باید با نشست کاربری معتبر وارد شوید."
            )
        challenge = payload.get("challenge", "")
        client_nonce = payload.get("client_nonce", "")
        client_device_id = payload.get("device_id", "")
        proof = payload.get("proof", "")
        username = str(authenticated_username).strip()
        claimed_username = str(payload.get("username") or "").strip()
        if (
            not isinstance(challenge, str) or len(challenge) != 48
            or not isinstance(client_nonce, str)
            or not 1 <= len(client_nonce) <= 128
            or not isinstance(client_device_id, str)
            or not 1 <= len(client_device_id) <= 128
            or not isinstance(proof, str) or len(proof) != 64
            or (claimed_username and claimed_username != username)
        ):
            raise ValueError("داده جفت‌سازی معتبر نیست.")
        with self._lock:
            created = self._challenges.pop(challenge, None)
            expected = hmac.new(
                self.pin.encode("ascii"),
                f"{challenge}:{client_nonce}:{client_device_id}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            if (
                created is None
                or time.monotonic() - created > PAIR_WINDOW_SECONDS
                or not client_device_id
                or not hmac.compare_digest(expected, str(proof))
            ):
                raise PermissionError("PIN اشتباه است یا مهلت اتصال پایان یافته است.")
            if not username:
                raise PermissionError(
                    "برای جفت‌سازی، ورود با حساب دارای مجوز همگام‌سازی لازم است."
                )
            from electrocalc.auth import permissions as perm_module
            from electrocalc.auth import users as users_module
            user = users_module.get_user(username)
            if (
                not user
                or not users_module.active_status(user)
                or not perm_module.has_permission(user, "sync.manage")
            ):
                raise PermissionError(
                    "کاربر اعلام‌شده مجاز به همگام‌سازی نیست."
                )
            from electrocalc.core import audit as audit_module
            audit_module.log_action(
                username, "sync_pair", "device", client_device_id,
                "جفت‌سازی امن با دستگاه همتا",
                platform="lan_sync", status="success",
            )
            token = secrets.token_urlsafe(32)
            self._sessions[token] = {
                "expires": time.monotonic() + SESSION_SECONDS,
                "username": username,
            }
            return token

    def validate_session(self, token):
        return self._pair_session(token) is not None

    def _pair_session(self, token):
        with self._lock:
            entry = self._sessions.get(token)
            if entry is None:
                return None
            if entry["expires"] <= time.monotonic():
                self._sessions.pop(token, None)
                return None
            return entry

    def resolve_token(self, token):
        """هویت پشت توکن: نشست کاربر (موبایل/API) یا توکن جفت‌سازی دسکتاپ."""
        pair = self._pair_session(token)
        if pair is not None:
            from electrocalc.auth import permissions as perm_module
            from electrocalc.auth import users as users_module
            user = users_module.get_user(pair.get("username"))
            if (
                not user
                or not users_module.active_status(user)
                or not perm_module.has_permission(user, "sync.manage")
            ):
                with self._lock:
                    self._sessions.pop(token, None)
                raise PermissionError("نشست جفت‌شده دیگر مجاز به همگام‌سازی نیست.")
            return {
                "username": pair.get("username"),
                "platform": "windows",
                "kind": "pair",
                "session_id": None,
            }
        from electrocalc.auth import sessions as session_module
        info = session_module.validate_token(token, touch=True)
        return {
            "username": info["username"],
            "platform": info["platform"],
            "kind": "user",
            "session_id": info["session_id"],
        }

    def login_mobile(self, payload, ip_address=""):
        """ورود نسخه اندروید؛ نشست واقعی با همان مجوزهای دسکتاپ."""
        from electrocalc.auth import sessions as session_module
        from electrocalc.auth import users as users_module

        username = str(payload.get("username") or "").strip()
        password = str(payload.get("password") or "")
        device_id = str(payload.get("device_id") or "").strip()
        device_name = str(payload.get("device_name") or "").strip()
        if not username or not password:
            raise ValueError("نام کاربری و رمز عبور الزامی است.")

        result = session_module.start_login(
            username,
            password,
            platform="android",
            device_id=device_id,
            device_name=device_name,
            ip_address=ip_address,
        )
        user = users_module.get_user(result["user"]["username"])
        return {
            "token": result["token"],
            "expires_at": result["expires_at"],
            "session_id": result["session_id"],
            "user": users_module.safe_user_dict(user),
            "permissions": sorted(
                result["permissions"]
            ),
            "permissions_version": self._permissions_version(user),
        }

    def logout_token(self, token):
        pair = None
        with self._lock:
            pair = self._sessions.pop(token, None)
        if pair is not None:
            return True
        from electrocalc.auth import sessions as session_module
        session_module.logout(token)
        return True

    @staticmethod
    def _permissions_version(user):
        try:
            return int(user["permissions_version"] or 0)
        except (KeyError, IndexError, TypeError, ValueError):
            return 0

    @staticmethod
    def _user_for(username):
        from electrocalc.auth import users as users_module
        if not username:
            return None
        user = users_module.get_user(username)
        if not user or not users_module.active_status(user):
            raise PermissionError("حساب کاربری غیرفعال یا مسدود شده است.")
        return user

    def identity_payload(self, identity):
        """اطلاعات کاربر جاری برای /v1/me؛ مجوزها همیشه تازه از پایگاه داده."""
        from electrocalc.auth import permissions as perm_module
        from electrocalc.auth import users as users_module

        user = self._user_for(identity.get("username"))
        if user is None:
            raise PermissionError("هویت درخواست مشخص نیست.")
        effective = sorted(perm_module.get_effective_permissions(user))
        return {
            "username": identity["username"],
            "platform": identity["platform"],
            "kind": identity["kind"],
            "user": users_module.safe_user_dict(user),
            "permissions": effective,
            "permissions_version": self._permissions_version(user),
        }

    def mobile_summary(self, username):
        """شمارش‌های خلاصه برای موبایل؛ فقط بخش‌های مجاز."""
        from electrocalc.auth import permissions as perm_module

        user = self._user_for(username)
        if user is None:
            raise PermissionError("هویت درخواست مشخص نیست.")
        connection = get_connection()
        try:
            counts = {}
            for table, (view_perm, all_perm) in SUMMARY_ACCESS.items():
                if not perm_module.has_permission(user, view_perm):
                    continue
                try:
                    if perm_module.has_permission(user, all_perm):
                        query = f"SELECT COUNT(*) FROM {table}"
                        params = ()
                    elif table == "projects":
                        query = (
                            "SELECT COUNT(*) FROM projects WHERE created_by = ? "
                            "OR id IN (SELECT project_id FROM project_members "
                            "WHERE username = ?)"
                        )
                        params = (username, username)
                    elif table == "timesheets":
                        query = "SELECT COUNT(*) FROM timesheets WHERE username = ?"
                        params = (username,)
                    elif table == "materials":
                        query = "SELECT COUNT(*) FROM materials WHERE created_by = ?"
                        params = (username,)
                    elif table == "invoices":
                        query = "SELECT COUNT(*) FROM invoices WHERE created_by = ?"
                        params = (username,)
                    elif table == "tasks":
                        query = (
                            "SELECT COUNT(*) FROM tasks WHERE assigned_to = ? "
                            "OR created_by = ?"
                        )
                        params = (username, username)
                    else:
                        continue
                    row = connection.execute(query, params).fetchone()
                    counts[table] = int(row[0]) if row else 0
                except Exception:
                    counts[table] = 0
            return {"counts": counts, "generated_at": _utc_now()}
        finally:
            connection.close()

    def pair_with_peer(self, peer, pin):
        base_url = f"https://{peer['ip']}:{int(peer.get('port', HTTPS_PORT))}"
        from electrocalc.auth import security
        from electrocalc.auth import permissions as perm_module
        actor = security.require_actor()
        if not perm_module.has_permission(actor, "sync.manage"):
            raise PermissionError("مجوز مدیریت همگام‌سازی را ندارید.")
        session_token = actor.get("session_token")
        if not session_token:
            raise PermissionError("جفت‌سازی به نشست ورود معتبر نیاز دارد.")
        challenge_response = self._request_json("GET", f"{base_url}/v1/challenge")
        if challenge_response.get("device_id") != peer["device_id"]:
            raise ConnectionError("شناسه دستگاه پاسخ‌دهنده با دستگاه انتخاب‌شده مطابقت ندارد.")
        challenge = challenge_response["challenge"]
        client_nonce = secrets.token_hex(24)
        proof = hmac.new(
            pin.encode("ascii"),
            f"{challenge}:{client_nonce}:{self.device_id}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        response = self._request_json(
            "POST",
            f"{base_url}/v1/pair",
            {
                "challenge": challenge,
                "client_nonce": client_nonce,
                "device_id": self.device_id,
                "proof": proof,
                "username": actor["username"],
            },
            headers={"Authorization": f"Bearer {session_token}"},
        )
        return {"token": response["token"]}

    @staticmethod
    def _actor_name():
        try:
            from electrocalc.auth import security
            return security.actor_username() or ""
        except Exception:
            return ""

    def _last_sync(self, peer_id):
        connection = get_connection()
        try:
            key = f"lan_sync_last_{peer_id}"
            row = connection.execute(
                "SELECT value FROM app_settings WHERE key = ?", (key,),
            ).fetchone()
            return row["value"] if row else "1970-01-01T00:00:00+00:00"
        finally:
            connection.close()

    def _save_last_sync(self, peer_id, timestamp):
        connection = get_connection()
        try:
            connection.execute(
                "INSERT OR REPLACE INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)",
                (f"lan_sync_last_{peer_id}", timestamp, _utc_now()),
            )
            connection.commit()
        finally:
            connection.close()

    @staticmethod
    def _table_columns(cursor, table):
        return {row[1] for row in cursor.execute(f"PRAGMA table_info({table})")}

    def export_delta(self, since, username):
        """Return only the authenticated user's authorized change set."""
        from electrocalc.auth import permissions as perm_module

        if not isinstance(since, str) or len(since) > 64:
            raise ValueError("نشانگر زمانی همگام‌سازی معتبر نیست.")
        if not username:
            raise PermissionError("هویت کاربر همگام‌سازی الزامی است.")
        user = self._user_for(username)
        connection = get_connection()
        try:
            cursor = connection.cursor()
            result = {"tables": {}, "generated_at": _utc_now()}
            for table in TABLES:
                view_perm, all_perm, owner = TABLE_ACCESS[table]
                if not perm_module.has_permission(user, view_perm):
                    continue
                columns = self._table_columns(cursor, table)
                if not columns:
                    result["tables"][table] = []
                    continue
                timestamp_column = "updated_at" if "updated_at" in columns else "created_at"
                if timestamp_column not in columns:
                    result["tables"][table] = []
                    continue
                query = (
                    f"SELECT * FROM {table} "
                    f"WHERE COALESCE({timestamp_column}, '') > ?"
                )
                params = [since]
                if (
                    owner in columns
                    and not perm_module.has_permission(user, all_perm)
                ):
                    if table == "projects":
                        query += (
                            " AND (created_by = ? OR id IN ("
                            "SELECT project_id FROM project_members "
                            "WHERE username = ?))"
                        )
                        params.extend([username, username])
                    else:
                        query += f" AND {owner} = ?"
                        params.append(username)
                rows = cursor.execute(query, params).fetchall()
                result["tables"][table] = [dict(row) for row in rows]
            return result
        finally:
            connection.close()

    def merge_delta(self, payload, username):
        from electrocalc.auth import permissions as perm_module

        if not isinstance(payload, dict):
            raise ValueError("ساختار داده دریافتی معتبر نیست.")
        if not username:
            raise PermissionError("هویت کاربر همگام‌سازی الزامی است.")
        user = self._user_for(username)
        if not perm_module.has_permission(user, "sync.manage"):
            raise PermissionError(
                "مجوز مدیریت همگام‌سازی برای تبادل داده لازم است."
            )
        tables = payload.get("tables")
        if not isinstance(tables, dict):
            raise ValueError("ساختار داده دریافتی معتبر نیست.")
        unsupported_tables = set(tables) - set(TABLES)
        if unsupported_tables:
            raise ValueError("داده شامل جدول پشتیبانی‌نشده است.")
        connection = get_connection()
        merged_count = 0
        try:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.cursor()
            ordered_tables = list(tables)
            for table in ordered_tables:
                view_permission, all_permission, owner_column = TABLE_ACCESS[table]
                create_permission, edit_permission = TABLE_WRITE_ACCESS[table]
                can_merge_all = perm_module.has_permission(user, all_permission)
                can_create = perm_module.has_permission(user, create_permission)
                can_edit = perm_module.has_permission(user, edit_permission)
                can_manage_all = can_merge_all or can_edit
                if not perm_module.has_permission(user, view_permission):
                    raise PermissionError(
                        f"مجوز مشاهده جدول {table} را ندارید."
                    )
                rows = tables.get(table, [])
                if not isinstance(rows, list):
                    raise ValueError(f"داده جدول {table} معتبر نیست.")
                columns = self._table_columns(cursor, table)
                if not columns:
                    continue
                table_info = cursor.execute(f"PRAGMA table_info({table})").fetchall()
                primary_key = next((row[1] for row in table_info if row[5]), None)
                timestamp_column = "updated_at" if "updated_at" in columns else "created_at"
                for row in rows:
                    if not isinstance(row, dict):
                        raise ValueError("رکورد همگام‌سازی باید شیء باشد.")
                    if any(name not in columns for name in row):
                        raise ValueError(
                            "رکورد همگام‌سازی شامل ستون پشتیبانی‌نشده است."
                        )
                    safe_row = {key: value for key, value in row.items() if key in columns}
                    if (
                        not primary_key
                        or primary_key not in safe_row
                        or timestamp_column not in safe_row
                        or "created_at" not in safe_row
                    ):
                        raise ValueError(
                            "شناسه یا زمان رکورد همگام‌سازی وجود ندارد."
                        )
                    created_at = safe_row["created_at"]
                    if not isinstance(created_at, str) or not created_at.strip():
                        raise ValueError(
                            "زمان ایجاد رکورد همگام‌سازی معتبر نیست."
                        )
                    incoming_time = safe_row[timestamp_column]
                    if not isinstance(incoming_time, str) or not incoming_time.strip():
                        raise ValueError("زمان رکورد همگام‌سازی معتبر نیست.")
                    try:
                        datetime.fromisoformat(
                            incoming_time.replace("Z", "+00:00")
                        )
                    except ValueError as exc:
                        raise ValueError(
                            "زمان رکورد همگام‌سازی معتبر نیست."
                        ) from exc

                    existing = cursor.execute(
                        f"SELECT * FROM {table} WHERE {primary_key} = ?",
                        (safe_row[primary_key],),
                    ).fetchone()
                    if existing is None and not can_create:
                        raise PermissionError(
                            f"مجوز ایجاد رکورد در جدول {table} را ندارید."
                        )
                    if existing is not None and not can_edit and not can_merge_all:
                        raise PermissionError(
                            f"مجوز ویرایش رکورد در جدول {table} را ندارید."
                        )
                    if (
                        existing is not None
                        and str(existing["created_at"] or "") != created_at
                    ):
                        raise ValueError(
                            f"تعارض شناسه در جدول {table}؛ رکورد موجود حفظ شد."
                        )

                    if existing is not None and can_merge_all and not can_edit:
                        approval_fields = set(APPROVAL_FIELDS.get(table, ()))
                        unchanged_fields = {
                            primary_key, "created_at", timestamp_column
                        }
                        for column in columns:
                            if column in unchanged_fields or column in approval_fields:
                                continue
                            if (
                                column in safe_row
                                and safe_row[column] != existing[column]
                            ):
                                raise PermissionError(
                                    "ویرایش داده‌های رکورد به مجوز ویرایش نیاز دارد."
                                )

                    if not can_manage_all:
                        owner = safe_row.get(owner_column)
                        if not isinstance(owner, str) or owner != username:
                            raise PermissionError(
                                "همگام‌سازی فقط برای رکوردهای متعلق به "
                                "کاربر مجاز است."
                            )
                        if existing and existing[owner_column] != username:
                            raise PermissionError(
                                "به‌روزرسانی رکورد متعلق به کاربر دیگر مجاز نیست."
                            )
                        for field in APPROVAL_FIELDS.get(table, ()):
                            if field not in columns:
                                continue
                            default = "pending" if field == "status" else None
                            current = existing[field] if existing else default
                            incoming = safe_row.get(field, current)
                            if incoming != current:
                                raise PermissionError(
                                    "تغییر وضعیت تأیید به مجوز تأیید نیاز دارد."
                                )

                    existing_time = str(existing[timestamp_column] or "") if existing else ""
                    if existing and incoming_time <= existing_time:
                        continue
                    names = list(safe_row)
                    placeholders = ", ".join("?" for _ in names)
                    assignments = ", ".join(
                        f"{name} = excluded.{name}"
                        for name in names if name != primary_key
                    )
                    if not assignments:
                        continue
                    cursor.execute(
                        f"INSERT INTO {table} ({', '.join(names)}) VALUES ({placeholders}) "
                        f"ON CONFLICT({primary_key}) DO UPDATE SET {assignments}",
                        [safe_row[name] for name in names],
                    )
                    merged_count += 1
            connection.commit()
            return merged_count
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def sync_with_peer(self, peer, token, username=None):
        from electrocalc.auth import security
        from electrocalc.auth import permissions as perm_module
        actor = security.require_actor()
        if not perm_module.has_permission(actor, "sync.manage"):
            raise PermissionError("مجوز مدیریت همگام‌سازی را ندارید.")
        username = username or actor["username"]
        if username != actor["username"]:
            raise PermissionError("کاربر همگام‌سازی با نشست جاری مطابقت ندارد.")
        base_url = f"https://{peer['ip']}:{int(peer.get('port', HTTPS_PORT))}"
        since = self._last_sync(peer["device_id"])
        headers = {"Authorization": f"Bearer {token}"}
        query = urlencode({"since": since})
        remote_delta = self._request_json(
            "GET", f"{base_url}/v1/delta?{query}", headers=headers,
        )
        local_delta = self.export_delta(since, username or self._actor_name())
        posted = self._request_json(
            "POST", f"{base_url}/v1/merge", local_delta, headers=headers,
        )
        received_count = self.merge_delta(remote_delta, username)
        timestamp = _sync_snapshot_watermark(local_delta, remote_delta)
        self._save_last_sync(peer["device_id"], timestamp)
        return {"received": received_count, "sent": int(posted.get("merged", 0))}

    def update_package(self, identity):
        """مسیر بسته به‌روزرسانی این دستگاه برای همتا (نیازمند sync.manage)."""
        from electrocalc.auth import permissions as perm_module

        user = self._user_for(identity.get("username"))
        if identity.get("kind") != "user" or user is None:
            raise PermissionError("هویت درخواست مشخص نیست.")
        if not perm_module.has_permission(user, "sync.manage"):
            raise PermissionError("مجوز مدیریت همگام‌سازی را ندارید.")
        from electrocalc.core import updater
        return updater.build_update_package()

    def fetch_update_from_peer(self, peer, token):
        """دریافت بسته به‌روزرسانی از همتا و آماده‌سازی برای اجرای بعدی."""
        from electrocalc.auth import security
        from electrocalc.auth import permissions as perm_module

        actor = security.require_actor()
        if not perm_module.has_permission(actor, "sync.manage"):
            raise PermissionError("مجوز مدیریت همگام‌سازی را ندارید.")
        base_url = f"https://{peer['ip']}:{int(peer.get('port', HTTPS_PORT))}"
        request = Request(
            f"{base_url}/v1/update",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/zip",
            },
            method="GET",
        )
        updates_root = ensure_dir(data_dir() / "updates")
        dest_dir = ensure_dir(updates_root / "downloads")
        dest = dest_dir / f"peer-update-{self.device_id}.zip"
        part = dest.with_name(dest.name + ".part")
        max_bytes = 512 * 1024 * 1024
        try:
            with urlopen(
                request, timeout=30, context=_client_tls_context()
            ) as response, open(part, "wb") as handle:
                total = 0
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("بسته به‌روزرسانی بیش از حد مجاز است.")
                    handle.write(chunk)
            os.replace(part, dest)
        except HTTPError as exc:
            try:
                error = json.loads(exc.read().decode("utf-8")).get(
                    "error", str(exc))
            except Exception:
                error = str(exc)
            raise ConnectionError(error) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise ConnectionError(
                f"دریافت بسته به‌روزرسانی ناموفق بود: {exc}") from exc
        finally:
            part.unlink(missing_ok=True)

        from electrocalc.core import updater
        return updater.stage_update_package(str(dest))

    # ==================== دعوت کاربر جدید (بدون اکانت) ====================

    def create_invite_code(self):
        """کد دعوت یک‌بارمصرف ۸ کاراکتری برای پیوستن دستگاه بدون اکانت."""
        from electrocalc.auth import security
        security.require("sync.manage")
        code = "".join(
            secrets.choice(INVITE_ALPHABET) for _ in range(8)
        )
        with self._lock:
            now = time.monotonic()
            self._invite_codes = {
                k: v for k, v in self._invite_codes.items()
                if v["expires"] > now
            }
            self._invite_codes[code] = {"expires": now + INVITE_CODE_TTL}
        return {
            "code": code,
            "expires_in": INVITE_CODE_TTL,
        }

    def join_request(self, payload, ip_address=""):
        """دستگاه جدید با کد دعوت درخواست پیوستن می‌فرستد (بدون اکانت)."""
        if not isinstance(payload, dict):
            raise ValueError("ساختار درخواست معتبر نیست.")
        code = str(payload.get("invite_code") or "").strip().upper()
        device_id = str(payload.get("device_id") or "").strip()[:128]
        hostname = str(payload.get("hostname") or "").strip()[:128]
        if not code or not device_id:
            raise ValueError("کد دعوت و شناسه دستگاه الزامی است.")
        with self._lock:
            entry = self._invite_codes.pop(code, None)
            if entry is None or entry["expires"] <= time.monotonic():
                raise PermissionError("کد دعوت نامعتبر یا منقضی شده است.")
            now = time.monotonic()
            self._join_requests = {
                k: v for k, v in self._join_requests.items()
                if v["expires"] > now and v["status"] == "pending"
            }
            request_id = secrets.token_hex(16)
            status_token = secrets.token_urlsafe(24)
            self._join_requests[request_id] = {
                "request_id": request_id,
                "status_token": status_token,
                "device_id": device_id,
                "hostname": hostname or "دستگاه ناشناس",
                "ip": str(ip_address or ""),
                "status": "pending",
                "username": None,
                "expires": now + JOIN_REQUEST_TTL,
                "created_at": _utc_now(),
            }
        return {
            "request_id": request_id,
            "status_token": status_token,
            "status": "pending",
        }

    def _join_request_by_token(self, request_id, token):
        req = self._join_requests.get(str(request_id or ""))
        if (
            req is None
            or not token
            or not hmac.compare_digest(req["status_token"], str(token))
        ):
            raise PermissionError("درخواست پیوستن یافت نشد.")
        return req

    def join_status(self, request_id, token):
        req = self._join_request_by_token(request_id, token)
        if req["expires"] <= time.monotonic():
            return {"status": "expired"}
        return {
            "status": req["status"],
            "username": req.get("username"),
        }

    def join_data(self, request_id, token):
        """تحویل حساب کاربر تأییدشده به دستگاه جدید (فقط یک‌بار)."""
        req = self._join_request_by_token(request_id, token)
        if req["status"] != "approved" or not req.get("username"):
            raise PermissionError("درخواست پیوستن هنوز تأیید نشده است.")
        username = req["username"]
        conn = get_connection()
        try:
            user = conn.execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()
            if user is None:
                raise ValueError("کاربر تأییدشده یافت نشد.")
            perms = conn.execute(
                "SELECT * FROM user_permissions WHERE username = ?",
                (username,),
            ).fetchall()
            payload = {
                "user": dict(user),
                "permissions": [dict(r) for r in perms],
                "generated_at": _utc_now(),
            }
        finally:
            conn.close()
        with self._lock:
            self._join_requests.pop(req["request_id"], None)
        return payload

    def list_join_requests(self):
        """درخواست‌های پیوستن در انتظار؛ فقط برای رابط مدیریت."""
        from electrocalc.auth import security
        security.require("sync.manage")
        with self._lock:
            now = time.monotonic()
            self._join_requests = {
                k: v for k, v in self._join_requests.items()
                if v["expires"] > now
            }
            return [
                {
                    "request_id": v["request_id"],
                    "hostname": v["hostname"],
                    "ip": v["ip"],
                    "device_id": v["device_id"],
                    "status": v["status"],
                    "username": v.get("username"),
                    "created_at": v["created_at"],
                }
                for v in self._join_requests.values()
            ]

    def _find_join_request(self, request_id):
        req = self._join_requests.get(str(request_id or ""))
        if req is None or req["expires"] <= time.monotonic():
            raise ValueError("درخواست پیوستن یافت نشد یا منقضی شده است.")
        return req

    def approve_join(self, request_id, username):
        """تأیید پیوستن و تخصیص حساب کاربر موجود به دستگاه."""
        from electrocalc.auth import security
        from electrocalc.auth import users as users_module
        actor = security.require_actor()
        if not security.has("sync.manage"):
            raise PermissionError("مجوز مدیریت همگام‌سازی را ندارید.")
        req = self._find_join_request(request_id)
        if req["status"] != "pending":
            raise ValueError("این درخواست قبلاً پردازش شده است.")
        username = str(username or "").strip()
        user = users_module.get_user(username)
        if not user or not users_module.active_status(user):
            raise ValueError("کاربر انتخاب‌شده فعال نیست.")
        req["status"] = "approved"
        req["username"] = username
        from electrocalc.core import audit as audit_module
        audit_module.log_action(
            actor["username"], "sync_join_approve", "device",
            req["device_id"],
            f"تأیید پیوستن {req['hostname']} با حساب {username}",
            platform="lan_sync", status="success",
        )
        return {"status": "approved", "username": username}

    def reject_join(self, request_id):
        from electrocalc.auth import security
        security.require("sync.manage")
        req = self._find_join_request(request_id)
        req["status"] = "rejected"
        return {"status": "rejected"}

    @staticmethod
    def apply_join_data(payload):
        """نوشتن کاربر و مجوزهای دریافتی در دیتابیس محلی دستگاه جدید."""
        if not isinstance(payload, dict):
            raise ValueError("داده دریافتی معتبر نیست.")
        user = payload.get("user")
        if not isinstance(user, dict) or not user.get("username"):
            raise ValueError("حساب کاربری در پاسخ وجود ندارد.")
        conn = get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.cursor()
            ucols = {
                row[1] for row in cursor.execute("PRAGMA table_info(users)")
            }
            safe_user = {
                k: v for k, v in user.items() if k in ucols
            }
            names = list(safe_user)
            if "username" not in names or "password_hash" not in names:
                raise ValueError("ساختار حساب کاربری ناقص است.")
            cursor.execute(
                f"INSERT OR REPLACE INTO users ({', '.join(names)}) "
                f"VALUES ({', '.join('?' for _ in names)})",
                [safe_user[n] for n in names],
            )
            username = safe_user["username"]
            pcols = {
                row[1]
                for row in cursor.execute(
                    "PRAGMA table_info(user_permissions)"
                )
            }
            cursor.execute(
                "DELETE FROM user_permissions WHERE username = ?",
                (username,),
            )
            for perm in payload.get("permissions") or []:
                if not isinstance(perm, dict):
                    continue
                row = {k: v for k, v in perm.items() if k in pcols}
                if "username" not in row or "permission_key" not in row:
                    continue
                row["username"] = username
                names = list(row)
                cursor.execute(
                    f"INSERT INTO user_permissions ({', '.join(names)}) "
                    f"VALUES ({', '.join('?' for _ in names)})",
                    [row[n] for n in names],
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _request_json(method, url, payload=None, headers=None):
        if not url.lower().startswith("https://"):
            raise ValueError("همگام‌سازی فقط از طریق HTTPS مجاز است.")
        body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request_headers = {"Accept": "application/json"}
        if body is not None:
            request_headers["Content-Type"] = "application/json; charset=utf-8"
        if headers:
            request_headers.update(headers)
        request = Request(url, data=body, headers=request_headers, method=method)
        try:
            with urlopen(
                request, timeout=8, context=_client_tls_context()
            ) as response:
                data = response.read(MAX_BODY_SIZE + 1)
            if len(data) > MAX_BODY_SIZE:
                raise ValueError("پاسخ دستگاه بیش از اندازه مجاز است.")
            return json.loads(data.decode("utf-8"))
        except HTTPError as exc:
            try:
                error = json.loads(exc.read().decode("utf-8")).get("error", str(exc))
            except Exception:
                error = str(exc)
            raise ConnectionError(error) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise ConnectionError(f"ارتباط با دستگاه ناموفق بود: {exc}") from exc
