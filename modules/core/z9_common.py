"""Z9 Control Center Shared Backend Helpers (Zero External Dependencies).

Centralizes common JSON persistence, UTC ISO timestamps, audit logging, and
topology node helpers so feature modules do not duplicate boilerplate.
"""
from __future__ import annotations

import hmac
import http.client
import io
import ipaddress
import json
import math
import os
import re
import socket
import ssl
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


def ps_literal(value: Any) -> str:
    """The value as a PowerShell '...' string. PowerShell also ends such a string at a typographic quote."""
    return "'" + re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", str(value)) + "'"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def exact_now_iso() -> str:
    """now_iso() with microseconds."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def local_now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def make_ssl_ctx(insecure: bool) -> ssl.SSLContext:
    """TLS context for device/router APIs; self-signed certificates are allowed when insecure."""
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if insecure:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        num = float(val)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None


class NumberError(ValueError):
    """A number from outside that is missing, not a number, or out of range. refusal() is the answer for the caller."""

    def __init__(self, name: str, low: float, high: float) -> None:
        self.name, self.low, self.high = name, f"{low:g}", f"{high:g}"
        super().__init__(f"{name} must be a number from {self.low} to {self.high}.")

    def refusal(self) -> dict[str, Any]:
        return {"ok": False, "error_key": "errNumberRange", "error": str(self),
                "error_params": {"name": self.name, "min": self.low, "max": self.high}}


class KeyedError(ValueError):
    """A refusal the page shows in the user's language: a language key, the English text and what goes in it."""

    def __init__(self, key: str, text: str, params: dict[str, Any] | None = None) -> None:
        self.key, self.params = key, dict(params or {})
        super().__init__(text)

    def refusal(self) -> dict[str, Any]:
        return {"ok": False, "error_key": self.key, "error": str(self), "error_params": self.params}


def no_permission(permission: str) -> dict[str, Any]:
    """The 403 answer for a signed-in user without this Business Mode permission."""
    return KeyedError("errNoPermission", f"Missing permission: {permission}", {"permission": permission}).refusal()


def list_full(limit: int) -> KeyedError:
    return KeyedError("honeypotErrFull", f"At most {limit} can be saved. Delete one first.", {"n": limit})


def number_between(name: str, value: Any, low: float, high: float) -> float:
    """The value as a number from low to high, or NumberError."""
    num = None if isinstance(value, bool) else to_float(value)
    if num is None or not low <= num <= high:
        raise NumberError(name, low, high)
    return num


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_a: Any, **_k: Any) -> None:
        return None


def _whole_error(exc: urllib.error.HTTPError) -> urllib.error.HTTPError:
    """The same error with its text already read. A server that cuts the line after a refusal must not hide the refusal."""
    try:
        raw = exc.read(1_000_000)
    except (OSError, http.client.HTTPException):
        raw = b""
    exc.close()
    return urllib.error.HTTPError(exc.url, exc.code, exc.msg, exc.headers, io.BytesIO(raw))


def open_url(req: Any, timeout: float, insecure: bool = False, context: ssl.SSLContext | None = None, handlers: tuple[Any, ...] = ()) -> Any:
    """urlopen for requests that carry a password or token: urllib would send it along to wherever a redirect points."""
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=context or make_ssl_ctx(insecure)), NoRedirect(), *handlers)
    try:
        return opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as exc:
        if exc.code in (301, 302, 303, 307, 308):
            to = url_without_secrets(urllib.parse.urljoin(exc.url or "", exc.headers.get("Location") or ""))
            exc.close()
            raise KeyedError("errRedirected", f"The server points to another address: {to}. Enter that address if it is the right one.",
                             {"url": to}) from None
        raise _whole_error(exc) from None
    except (OSError, http.client.HTTPException) as exc:
        host = urllib.parse.urlsplit(req.full_url if isinstance(req, urllib.request.Request) else req).netloc.rsplit("@", 1)[-1]
        why = getattr(exc, "reason", None) or exc
        raise KeyedError("commonWrFailed", f"{host} did not answer: {why}", {"vendor": host, "detail": str(why)}) from exc


def fetch_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 10.0,
    verify_ssl: bool = True,
) -> dict[str, Any]:
    """A JSON answer of a service. An error answer becomes a RuntimeError with the first part of its text."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    ctx = make_ssl_ctx(not verify_ssl) if url.startswith("https://") else None
    try:
        # What carries the client secret or the user's token does not follow a redirect to somewhere else.
        secret = body is not None or "Authorization" in (headers or {})
        with (open_url(req, timeout, context=ctx) if secret else urllib.request.urlopen(req, timeout=timeout, context=ctx)) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:240]
        raise RuntimeError(f"HTTP {e.code}: {detail}") from e


def service_refused(service: str, status: int, detail: Any) -> KeyedError:
    detail = " ".join(str(detail or "").split())[:220]
    return KeyedError("errServiceAnswer", f"{service} answered HTTP {status}: {detail}", {"service": service, "status": status, "detail": detail})


def service_failed(service: str, exc: Exception) -> dict[str, Any]:
    """The answer for a card when a device or service could not be read, with a text that can be translated."""
    if isinstance(exc, KeyedError):
        return exc.refusal()
    if isinstance(exc, urllib.error.HTTPError):
        return service_refused(service, exc.code, exc.reason).refusal()
    why = str(getattr(exc, "reason", None) or exc)
    return KeyedError("commonWrFailed", f"{service} did not answer: {why}", {"vendor": service, "detail": why}).refusal()


def ask_json(service: str, req: urllib.request.Request, timeout: float) -> dict[str, Any]:
    """The JSON answer of a cloud service such as Google or Microsoft, or a KeyedError with its own reason."""
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace") or "{}")
    except urllib.error.HTTPError as exc:
        raw = _whole_error(exc).read().decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
            err = data.get("error")  # an API: {"error": {"message"}}, a sign-in: {"error", "error_description"}
            why = err.get("message") if isinstance(err, dict) else data.get("error_description") or err
        except (ValueError, AttributeError):
            why = ""
        raise service_refused(service, exc.code, why or exc.reason) from exc
    except OSError as exc:
        why = getattr(exc, "reason", None) or exc
        raise KeyedError("commonWrFailed", f"{service} did not answer: {why}", {"vendor": service, "detail": str(why)}) from exc


def _origin(url: Any) -> tuple[str, str, int]:
    s = str(url or "").strip()
    try:
        u = urllib.parse.urlsplit(s if "://" in s else "https://" + s)
        return u.scheme.lower(), (u.hostname or "").lower(), u.port or (80 if u.scheme.lower() == "http" else 443)
    except ValueError:
        return "", s, 0


SECRET_MASK = "•" * 8  # stands for a saved secret in an answer; sent back unchanged, it means: keep what is saved


def secret_hint(val: Any) -> str:
    """A saved secret as the page may show it: its last four characters. A ${...} reference is shown as it is."""
    s = str(val or "")
    if not s:
        return ""
    if s.startswith("${"):
        return s
    return SECRET_MASK + s[-4:] if len(s) > 6 else "•" * 6


def secret_for(typed: Any, saved: Any, new_url: Any, saved_url: Any) -> str:
    """The password or token to use with an address. An empty field means the saved one, but only for the server it was
    saved for: otherwise a changed address would be enough to have it sent anywhere."""
    secret = str(typed or "").strip()
    if secret or not saved:
        return secret
    if _origin(new_url) != _origin(saved_url):
        raise KeyedError("errSecretNewAddress", "The address changed. Enter the password or token again.")
    return str(saved)


class Remembered:
    """Good answers of an outside service, kept for a while so that not every opened page asks it again."""

    def __init__(self, seconds: float) -> None:
        self.seconds, self._lock, self._last = seconds, threading.Lock(), ("", 0.0, None)

    def get(self, key: Any, make: Callable[[], dict[str, Any]], fresh: bool = False) -> dict[str, Any]:
        k = json.dumps(key, sort_keys=True, default=str)
        with self._lock:
            old, at, val = self._last
        if not fresh and val is not None and old == k and time.monotonic() - at < self.seconds:
            return val
        val = make()
        if val.get("ok"):
            with self._lock:
                self._last = (k, time.monotonic(), val)
        return val


def add_reason(why: list[Exception] | None, exc: Exception) -> None:
    """For a check that answers None when it fails: `why`, when given, gets the reason."""
    if why is not None:
        why.append(exc)


def plain_reason(exc: Exception) -> str:
    """The reason itself: urllib wraps it as <urlopen error ...>."""
    return str(getattr(exc, "reason", "") or exc) if not hasattr(exc, "code") else str(exc)


def redact_secret(text: str, secret: str = "") -> str:
    cleaned = str(text or "")
    if secret and len(secret) >= 3:
        cleaned = cleaned.replace(secret, "***")
    cleaned = re.sub(r"(Bearer\s+)\S+", r"\1***", cleaned, flags=re.IGNORECASE)
    return cleaned


def ipv6_literal(host: Any) -> str:
    """An IPv6 address, typed with or without [ ], in its short form without them. "" for anything else, also with a %zone."""
    try:
        return str(ipaddress.IPv6Address(re.sub(r"^\[(.*)\]$", r"\1", str(host or "").strip()))) if "%" not in str(host) else ""
    except ValueError:
        return ""


def url_host(host: Any) -> str:
    """The host as it stands in a URL or before a port: an IPv6 address needs [ ] there."""
    v6 = ipv6_literal(host)
    return f"[{v6}]" if v6 else str(host or "").strip()


def split_host_port(text: Any, default: int) -> tuple[str, int]:
    """host, host:port, 2001:db8::1 or [2001:db8::1]:port. An IPv6 address without [ ] has no port."""
    s = str(text or "").strip()
    m = None if ipv6_literal(s) else re.fullmatch(r"(\[[^\]]*\]|[^:]*):(\d{1,5})", s)
    host, port = (m[1], int(m[2])) if m else (s, default)
    return ipv6_literal(host) or host, port


def build_base_url(raw_host: str, default_scheme: str) -> tuple[str, str]:
    cleaned = (raw_host or "").strip().rstrip("/")
    if not cleaned:
        return "", ""
    if not re.match(r"^https?://", cleaned, re.IGNORECASE):
        cleaned = f"{default_scheme}://{url_host(cleaned)}"
    parsed = urllib.parse.urlsplit(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return "", ""
    base_url = f"{parsed.scheme}://{parsed.netloc}"
    return base_url, (parsed.hostname or "").strip().lower()


class UnixHTTPConnection(http.client.HTTPConnection):
    """HTTP over a Unix socket (the local Docker Engine at /var/run/docker.sock)."""

    def __init__(self, socket_path: str, timeout: float = 4.0) -> None:
        super().__init__("localhost", timeout=timeout)
        self._socket_path = socket_path

    def connect(self) -> None:
        if not hasattr(socket, "AF_UNIX"):
            raise OSError("Unix domain sockets not supported on this OS")
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self._socket_path)
        self.sock = sock


def http_get_text(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout_sec: float = 2.0,
    insecure_ssl: bool = False,
    secret_to_redact: str = "",
) -> str:
    req_headers = {"User-Agent": "LanMap-Metrics/1.0", **(headers or {})}
    req = urllib.request.Request(url, headers=req_headers, method="GET")
    ctx = make_ssl_ctx(True) if url.lower().startswith("https://") and insecure_ssl else None
    try:
        if secret_to_redact:  # open_url: a redirect must not carry the key along
            with open_url(req, timeout_sec, context=ctx) as resp:
                return resp.read().decode("utf-8", errors="replace")
        with urllib.request.urlopen(req, timeout=timeout_sec, context=ctx) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except KeyedError:
        raise
    except Exception as exc:
        raise RuntimeError(redact_secret(str(exc), secret_to_redact)) from exc


# The files this thread could not open: what it wants to save next was built without them.
_not_read = threading.local()
# Damaged files seen since the start: path -> (time stamp and size of the file, the kept copy).
_damaged: dict[str, tuple[tuple[int, int], Path]] = {}
_damage_listeners: list[Callable[[Path, Path], None]] = []
DAMAGED_MARK = ".damaged-"


def on_damaged_file(listener: Callable[[Path, Path], None]) -> None:
    """Calls listener(file, kept copy) once for every damaged data file, also for those found before this call. It runs on a
    thread of its own: whoever read the file may hold a lock."""
    _damage_listeners.append(listener)
    for path, (_sig, kept) in list(_damaged.items()):
        threading.Thread(target=listener, args=(Path(path), kept), daemon=True).start()


def _keep_damaged(path: Path, raw: bytes, sig: tuple[int, int]) -> None:
    """Keeps a damaged file under another name, once. The name does not end in .json, so no list of data files picks it up."""
    seen = _damaged.get(str(path))
    if seen and seen[0] == sig and seen[1].is_file():
        return
    base = f"{path.name}{DAMAGED_MARK}{time.strftime('%Y%m%d-%H%M%S', time.localtime(sig[0] / 1e9))}"
    kept, n = path.with_name(base), 1
    while kept.exists() and kept.read_bytes() != raw:
        n += 1
        kept = path.with_name(f"{base}-{n}")
    if not kept.exists():
        fd, tmp_name = tempfile.mkstemp(prefix=".damaged.", suffix=".tmp", dir=str(path.parent))  # readable by the server only
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        os.replace(tmp_name, kept)
    _damaged[str(path)] = (sig, kept)
    for listener in _damage_listeners:
        threading.Thread(target=listener, args=(path, kept), daemon=True).start()


def keep_damaged(path: Path) -> None:
    """For files that are not JSON: keeps a damaged one under another name before it is replaced."""
    stat = path.stat()
    _keep_damaged(path, path.read_bytes(), (stat.st_mtime_ns, stat.st_size))


def _unreadable(path: Path, exc: OSError) -> KeyedError:
    reason = exc.strerror or type(exc).__name__  # not str(exc): it holds the whole path
    return KeyedError("fileErrUnreadable", f"{path.name} cannot be read right now, so nothing was changed: {reason}",
                      {"file": path.name, "reason": reason})


def _marks() -> dict[str, KeyedError]:
    if not hasattr(_not_read, "files"):
        _not_read.files = {}
    return _not_read.files


def load_json(path: Path, default: Any, kind: type | tuple[type, ...] | None = None) -> Any:
    """The data of a JSON file, or default when there is no such file. A damaged file (or one that does not hold a kind) is kept
    under another name, and default comes back. A file that is there but cannot be opened raises a KeyedError: "empty" would be
    wrong, and until it can be read again write_json() does not save over it."""
    path = Path(path)
    try:
        with _file_lock(path):
            stat, raw = _patiently(lambda: (path.stat(), path.read_bytes()))
        try:
            data = json.loads(raw.decode("utf-8-sig"))
            good = kind is None or isinstance(data, kind)
        except ValueError:
            good = False
        if not good:
            _keep_damaged(path, raw, (stat.st_mtime_ns, stat.st_size))
    except (FileNotFoundError, NotADirectoryError):
        good = False
    except OSError as exc:
        _marks()[str(path)] = refused = _unreadable(path, exc)
        raise refused from exc
    _marks().pop(str(path), None)
    return data if good else default


def read_json(path: Path, default: Any, kind: type | tuple[type, ...] | None = None) -> Any:
    """load_json() for pages and loops that can do without the file: default also when it cannot be opened."""
    try:
        return load_json(path, default, kind)
    except KeyedError:
        return default


def load_nodes(topology_path: Path) -> list[dict[str, Any]]:
    """The devices of the map."""
    topo = read_json(topology_path, {})
    return topo.get("nodes", []) if isinstance(topo, dict) else []


# Held only while a file is read or replaced, never around anything else, so it cannot wait for another lock. Windows
# refuses to replace an open file: with this, a reader and a writer inside Z9 never meet.
_FILE_LOCKS: dict[str, threading.Lock] = {}
_FILE_LOCKS_LOCK = threading.Lock()


def _file_lock(path: Any) -> threading.Lock:
    with _FILE_LOCKS_LOCK:
        return _FILE_LOCKS.setdefault(os.path.normcase(os.path.abspath(path)), threading.Lock())


def _patiently(action: Callable[[], Any]) -> Any:
    """Runs a file action again for up to a second while Windows refuses it because another program (a virus scanner, a backup)
    has the file open."""
    for wait in (0.005, 0.01, 0.02, 0.04, 0.08, 0.15, 0.3, 0.4) if os.name == "nt" else ():
        try:
            return action()
        except PermissionError:
            time.sleep(wait)
    return action()


def replace_file(tmp: Any, target: Any) -> None:
    """os.replace() that waits for whoever is reading the target."""
    with _file_lock(target):
        _patiently(lambda: os.replace(tmp, target))


def read_text_file(path: Path, encoding: str = "utf-8") -> str:
    """The text of a file that may be replaced at this very moment."""
    with _file_lock(path):
        return _patiently(lambda: path.read_text(encoding=encoding))


def active_map_file(data_dir: Path) -> Path:
    """The map file that the server works with, for code that gets only the data directory (z9_client_networks.py switches it)."""
    active = read_json(Path(data_dir) / "workspaces" / "active.json", {}, dict)
    wid = str(active.get("activeId") or "")
    if re.fullmatch(r"[a-z0-9_-]{1,60}", wid) and wid != "default":
        return Path(data_dir) / "workspaces" / wid / "topology.json"
    return Path(data_dir) / "topology.json"


def write_json(path: Path, data: Any, compact: bool = False) -> None:
    """Saves data in one step, readable by the server only. Refuses (KeyedError) when this thread's last read of the file failed:
    the data would then be built on an empty file."""
    path = Path(path)
    refused = _marks().pop(str(path), None)
    if refused:
        raise refused
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, separators=(",", ":")) if compact else json.dumps(data, indent=2, ensure_ascii=False)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        replace_file(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def append_audit(data_dir: Path, action: str, actor: str = "admin", agent_id: str = "", detail: str = "") -> None:
    try:
        p = data_dir / "rmm_audit.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        entry = {"ts": now_iso(), "action": action, "actor": actor, "detail": detail}
        if agent_id:
            entry["agent_id"] = agent_id
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def csv_cell(value: Any) -> Any:
    """Text for a CSV cell: a leading = + - @ would run as a formula in a spreadsheet, so it gets a ' in front."""
    return "'" + value if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def first_node_ip(node: dict[str, Any]) -> str:
    if not isinstance(node, dict):
        return ""
    ip = str(node.get("ip") or "").strip()
    if ip:
        return ip
    ips = node.get("ips")
    if isinstance(ips, list) and ips:
        return str(ips[0] or "").strip()
    return next(iter(node_ipv6(node)), "")


def node_ipv6(node: Any) -> list[str]:
    """The IPv6 addresses of a map device: those that were typed, then those that a scan found."""
    parts = [node.get(k) for k in ("ipv6", "ipv6Found")] if isinstance(node, dict) else []
    return list(dict.fromkeys(a for part in parts if isinstance(part, list) for a in map(ipv6_literal, part) if a))


def node_ips(node: Any) -> list[str]:
    """Every address of a map device, the main one first. The map keeps them in "ips"; a few imports only set "ip"."""
    if not isinstance(node, dict):
        return []
    more = node.get("ips") if isinstance(node.get("ips"), list) else []
    return list(dict.fromkeys(s for s in (str(x or "").strip() for x in (node.get("ip"), *more)) if s))


def has_address(node: Any, host: str) -> bool:
    """The device has this IPv4 or IPv6 address on the map."""
    v6 = ipv6_literal(host)
    return bool(host) and (host in node_ips(node) or bool(v6) and v6 in node_ipv6(node))


def put_address(node: dict[str, Any], host: str, old: Any = "") -> None:
    """Writes down where the device answered, in place of `old`. An IPv6 address has a field of its own."""
    if host and not has_address(node, host):
        key = "ipv6" if ipv6_literal(host) else "ips"
        for k in ("ips", "ipv6"):
            if old and old != host and isinstance(node.get(k), list):
                node[k] = [a for a in node[k] if a != old]
        node[key] = [*(node[key] if isinstance(node.get(key), list) else []), host]


def map_networks(topology: Any) -> list[str]:
    """The networks the map knows, as saved ("192.0.2.0/24"): those of the network settings and the one of the first scan."""
    meta = (topology or {}).get("meta") or {}
    listed = [x.get("cidr") if isinstance(x, dict) else x for x in (meta.get("networks") or [])] + [meta.get("subnet")]
    return list(dict.fromkeys(s for s in (str(x or "").strip() for x in listed) if s))


def node_ports(node: Any) -> list[int]:
    """Every open port of a map device: the ones a scan found and those of its services."""
    if not isinstance(node, dict):
        return []
    listed = [x for key in ("ports", "services") if isinstance(node.get(key), list) for x in node[key]]
    out = set()
    for x in listed:
        try:
            out.add(int(x.get("port") if isinstance(x, dict) else x))
        except (TypeError, ValueError):
            continue
    return sorted(p for p in out if 1 <= p <= 65535)


def sockets_apart(topo: Any) -> None:
    """The sockets of a switch belong in "switchPorts"; "ports" is only for the numbers of open ports. Maps saved by older
    versions, and pages that still have such a map open, keep both in "ports"."""
    for node in (topo.get("nodes") if isinstance(topo, dict) else None) or []:
        rows = node.get("ports") if isinstance(node, dict) else None
        if isinstance(rows, list) and any(isinstance(p, dict) for p in rows):
            node.setdefault("switchPorts", [p for p in rows if isinstance(p, dict)])
            node["ports"] = [p for p in rows if not isinstance(p, dict)]
            if not node["ports"]:
                del node["ports"]


def validate_ipv4(raw_ip: Any) -> str:
    """Strictly validate an IPv4 address string and return canonical dotted-quad text."""
    try:
        return str(ipaddress.IPv4Address(raw_ip.strip()))
    except (AttributeError, ValueError):
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.") from None


def validate_ip(raw_ip: Any) -> str:
    """An IPv4 or IPv6 address in its short form; KeyedError for anything else."""
    return ipv6_literal(raw_ip) or validate_ipv4(raw_ip)


def ip_or_blank(text: Any, version: int) -> str:
    """The address in an answer from outside when it is one of this version; "" for anything else, such as a sign-in page."""
    try:
        ip = ipaddress.ip_address(str(text or "").strip())
    except ValueError:
        return ""
    return str(ip) if ip.version == version else ""


def clean_mac(raw: Any) -> str:
    """AA:BB:CC:DD:EE:FF from any usual way to write it, or "" when it is no device's address."""
    s = str(raw or "").strip().upper()
    if not re.fullmatch(r"[0-9A-F]{2}([:-]?[0-9A-F]{2}){5}|[0-9A-F]{4}(\.[0-9A-F]{4}){2}", s):
        return ""
    h = re.sub(r"[^0-9A-F]", "", s)
    return "" if h in ("0" * 12, "F" * 12) else ":".join(h[i:i + 2] for i in range(0, 12, 2))


def node_macs(node: Any) -> list[str]:
    """Every MAC address of a map device. "macs" is the list; "mac" may hold several, as "A / B"."""
    if not isinstance(node, dict):
        return []
    more = node.get("macs") if isinstance(node.get("macs"), list) else []
    return list(dict.fromkeys(m for m in map(clean_mac, [*more, *re.split(r"[/,;\s]+", str(node.get("mac") or ""))]) if m))


def main_ip_follows(topo: dict[str, Any]) -> None:
    """A scan and the editor change "ips" only. A main address ("ip") that is no longer among them becomes the first of its kind
    (IPv4 or IPv6) there; with none of its kind it stays."""
    for node in topo.get("nodes") or []:
        if isinstance(node, dict) and node.get("ip") and isinstance(node.get("ips"), list) and node["ip"] not in node["ips"]:
            node["ip"] = next((ip for ip in node["ips"] if ip and (":" in str(ip)) == (":" in str(node["ip"]))), node["ip"])


def same_secret(given: Any, expected: Any) -> bool:
    """Whether a caller knows the secret. As bytes: compare_digest() raises on text with letters outside ASCII. Without an
    expected secret nobody does."""
    want = str(expected or "").encode("utf-8", "replace")
    return bool(want) and hmac.compare_digest(str(given or "").strip().encode("utf-8", "replace"), want)


def one_caller(address: Any) -> str:
    """Whom a limit on wrong passwords counts: an IPv4 address, or for IPv6 the /64 network, since one computer may take any address in it."""
    try:
        ip = ipaddress.ip_address(str(address or "").split("%", 1)[0])
    except ValueError:
        return str(address or "")
    return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 and not ip.is_loopback else str(ip)


def caller_address(headers: Any, connection: str) -> str:
    """Who called, for a log: the address of the connection, and behind it the one a proxy names. That header can be
    written by anyone, so it never stands alone."""
    try:
        named = str(ipaddress.ip_address(str(headers.get("X-Forwarded-For") or "").split(",")[0].strip()))
    except ValueError:
        named = ""
    return f"{connection} \u2190 {named}" if named and named != connection else connection


def url_without_secrets(url: Any) -> str:
    """An address to show: without the user, password and query, which may hold a token."""
    s = str(url or "").strip()
    try:
        u = urllib.parse.urlsplit(s)
        host = u.netloc.rsplit("@", 1)[-1]
        return urllib.parse.urlunsplit((u.scheme, host, u.path, "…" if u.query else "", ""))
    except ValueError:
        return ""


def kept_url(new: Any, old: Any) -> str:
    """The address to store: sending back the shown form of the saved one keeps the saved one."""
    n = str(new or "").strip()
    return str(old) if old and n == url_without_secrets(old) else n


def is_node_online(node: dict[str, Any]) -> bool:
    if not isinstance(node, dict):
        return False
    return bool(node.get("online")) or str(node.get("status") or "").lower() == "online"
