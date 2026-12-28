"""Response time, jitter and loss: one way to measure, for every card that shows them.

- Live Ping & Jitter Matrix (/api/v38/ping-matrix): the most important devices, one new sample each time it is shown.
- Latency & Cloud / Game-Server Matrix (/api/v46/ping-matrix*): targets that people add themselves.
- The mesh test of the performance card (/api/v24/perf/mesh-ping): all devices of the map at once, on demand.

A target is asked with a ping. When it doesn't answer pings, a TCP connection is timed instead. All samples of a target are
kept together, so a device has the same figures on both matrix cards.
"""
from __future__ import annotations

import collections
import concurrent.futures
import datetime
import os
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from z9_common import KeyedError, load_json, node_ips, now_iso, number_between, read_json, write_json

HOST_RE = r"[A-Za-z0-9:][A-Za-z0-9.:_%-]{0,252}"  # never starts with "-": a program would read that as an option
FALLBACK_PORTS = (443, 80, 53, 22)
KEEP_SAMPLES = 12
KEEP_SEC = 3600
FRESH_SEC = 5  # several open pages don't each ask the devices again
MAX_MESH_TARGETS = 64
MAX_SAVED_TARGETS = 64

# target -> (when, milliseconds or None, how: 0 = ping, else the TCP port)
_SAMPLES: dict[str, collections.deque[tuple[float, float | None, int]]] = {}
_SAMPLES_LOCK = threading.Lock()
_FILE_LOCK = threading.Lock()


# ── One sample ──────────────────────────────────────────────────────────────

def icmp_ms(ip: str, timeout: float = 1.5) -> float | None:
    """One ping with the program of the system. None when there is no answer."""
    if os.name == "nt":
        cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), ip]
    elif sys.platform == "darwin" and ":" in ip:  # ping there knows only IPv4, and ping6 has no option for the time to wait
        cmd = ["ping6", "-c", "1", ip]
    else:  # -W is in milliseconds on macOS, in seconds elsewhere
        cmd = ["ping", "-c", "1", "-W", str(int(timeout * 1000) if sys.platform == "darwin" else max(1, int(timeout))), ip]
    try:
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout + 1.5,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        took = (time.perf_counter() - t0) * 1000.0
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    # Windows also returns 0 when a router answers "destination unreachable"; only a real answer has a TTL (IPv4).
    # An IPv6 answer has none, but the line that names the address then has the time after "=" or "<".
    if proc.returncode != 0 or (os.name == "nt" and ":" not in ip and "TTL=" not in proc.stdout.upper()):
        return None
    if os.name == "nt" and ":" in ip and not any(ip in ln and re.search(r"[=<]\s*\d", ln) for ln in proc.stdout.lower().splitlines()):
        return None
    m = re.search(r"[=<]\s*(\d+(?:[.,]\d+)?)\s*ms", proc.stdout, re.I)  # the word before it is translated on Windows
    return round(float(m.group(1).replace(",", ".")) if m else took, 1)


def tcp_ms(ip: str, port: int, timeout: float = 1.5) -> float | None:
    """How long a TCP connection takes. A refused one is an answer too: the device is there."""
    t0 = time.perf_counter()
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            pass
    except ConnectionRefusedError:
        pass
    except (OSError, ValueError, OverflowError):
        return None
    return round((time.perf_counter() - t0) * 1000.0, 1)


def _address(host: str) -> str:
    """The address of a host name, so that the lookup doesn't count as response time. "" when there is none."""
    if not re.fullmatch(HOST_RE, host):
        return ""
    try:
        found = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return ""
    return str(min(found, key=lambda a: a[0] != socket.AF_INET)[4][0])


def _any_way(ip: str, port: int, timeout: float) -> tuple[float | None, int]:
    """(milliseconds or None, how it answered). With a port only that one is asked."""
    if port:
        return tcp_ms(ip, port, timeout), port
    ms = icmp_ms(ip, timeout)
    if ms is not None:
        return ms, 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(FALLBACK_PORTS)) as pool:
        for p, ms in zip(FALLBACK_PORTS, pool.map(lambda p: tcp_ms(ip, p, timeout), FALLBACK_PORTS)):
            if ms is not None:
                return ms, p
    return None, 0


def probe(host: str, port: int = 0, timeout: float = 1.5) -> float | None:
    """One answer from the host in milliseconds, or None. Keeps nothing."""
    ip = _address(str(host or "").strip())
    return _any_way(ip, port, timeout)[0] if ip else None


# ── Several samples, kept together ──────────────────────────────────────────

def _key(host: str, port: int) -> str:
    return f"{host.lower()} {port}"


def _kept(host: str, port: int) -> list[tuple[float, float | None, int]]:
    since = time.time() - KEEP_SEC
    with _SAMPLES_LOCK:
        return [x for x in _SAMPLES.get(_key(host, port), ()) if x[0] >= since]


def _keep(host: str, port: int, ms: float | None, how: int) -> None:
    now = time.time()
    with _SAMPLES_LOCK:
        for k in [k for k, v in _SAMPLES.items() if v[-1][0] < now - KEEP_SEC]:
            del _SAMPLES[k]
        _SAMPLES.setdefault(_key(host, port), collections.deque(maxlen=KEEP_SAMPLES)).append((now, ms, how))


def _measure_one(host: str, port: int, samples: int) -> list[float | None]:
    ip, run, silent = _address(host), [], False
    for _ in range(samples):
        # What answered a moment ago is asked the same way: a lost ping is a loss, not a reason to try something else.
        known = [how for _, ms, how in _kept(host, port)[-3:] if ms is not None]
        if not ip:
            ms, how = None, port
        elif known:
            how = known[-1]
            ms = tcp_ms(ip, how) if how else icmp_ms(ip)
        elif silent and not port:  # nothing answered in any way a moment ago; asking each way every time takes too long
            ms, how = icmp_ms(ip), 0
        else:
            ms, how = _any_way(ip, port, 1.5)
            silent = ms is None
        _keep(host, port, ms, how)
        run.append(ms)
    return run


def measure(targets: list[tuple[str, int, int]]) -> dict[tuple[str, int], list[float | None]]:
    """Asks all targets (host, port or 0, how many samples) at the same time. The samples of this run, by (host, port)."""
    todo = {(host, port): n for host, port, n in targets if n > 0}
    if not todo:
        return {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(32, len(todo))) as pool:
        return dict(zip(todo, pool.map(lambda t: _measure_one(t[0][0], t[0][1], t[1]), todo.items())))


def stats(values: list[float | None]) -> dict[str, Any]:
    """Average, smallest, largest, jitter (the average step from one answer to the next) and loss. None = not known."""
    ok = [v for v in values if v is not None]
    steps = [abs(b - a) for a, b in zip(ok, ok[1:])]
    return {
        "avgMs": round(sum(ok) / len(ok), 1) if ok else None,
        "minMs": min(ok) if ok else None,
        "maxMs": max(ok) if ok else None,
        "jitterMs": round(sum(steps) / len(steps), 1) if steps else None,
        "lossPct": round(100.0 * (len(values) - len(ok)) / len(values), 1) if values else None,
    }


# ── Live Ping & Jitter Matrix ───────────────────────────────────────────────

def _important_targets(saved: dict[str, Any], topology: dict[str, Any]) -> list[tuple[str, str]]:
    """(label, address): the ones from the settings, the critical and network devices of the map, and two on the internet."""
    out: dict[str, str] = {}
    for t in ((saved or {}).get("pingMatrix") or {}).get("targets") or []:
        if isinstance(t, dict) and re.fullmatch(HOST_RE, str(t.get("ip") or "").strip()):
            ip = str(t["ip"]).strip()
            out.setdefault(ip, str(t.get("label") or ip))
    for n in (topology or {}).get("nodes") or []:
        if len(out) >= 10:
            break
        if n.get("critical") or n.get("category") in ("router", "modem", "switch"):
            ip = next((x for x in node_ips(n) if re.fullmatch(HOST_RE, x)), "")
            if ip:
                out.setdefault(ip, str(n.get("label") or n.get("name") or ip))
    for label, ip in (("Cloudflare DNS", "1.1.1.1"), ("Google DNS", "8.8.8.8")):
        if len(out) < 12:
            out.setdefault(ip, label)
    return [(label, ip) for ip, label in out.items()]


def live_matrix(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    targets = _important_targets(saved, topology)
    ask = []
    for _, ip in targets:
        kept = _kept(ip, 0)
        if not kept or time.time() - kept[-1][0] >= FRESH_SEC:
            ask.append((ip, 0, 1 if len(kept) >= 3 else 3))  # one sample says nothing about jitter
    measure(ask)
    rows = []
    for label, ip in targets:
        history = [ms for _, ms, _ in _kept(ip, 0)]
        rows.append({"label": label, "ip": ip, "ms": history[-1] if history else None, **stats(history), "history": history})
    rows.sort(key=lambda r: (r["ms"] is None, r["label"].lower()))
    return {"ok": True, "targets": rows, "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S")}


# ── Latency & Cloud / Game-Server Matrix ────────────────────────────────────

_DEFAULT_TARGETS = (
    {"id": "pm-cf", "name": "Cloudflare DNS", "host": "1.1.1.1", "port": 443, "region": "Edge"},
    {"id": "pm-gg", "name": "Google DNS", "host": "8.8.8.8", "port": 443, "region": "Global"},
    {"id": "pm-q9", "name": "Quad9 DNS", "host": "9.9.9.9", "port": 443, "region": "Anycast"},
    {"id": "pm-aws", "name": "AWS eu-north-1", "host": "ec2.eu-north-1.amazonaws.com", "port": 443, "region": "Stockholm"},
    {"id": "pm-steam", "name": "Steam EU", "host": "store.steampowered.com", "port": 443, "region": "Gaming"},
)


def _file(data_dir: Path) -> Path:
    return Path(data_dir) / "v46_ping_matrix.json"


def _rows(raw: Any) -> list[dict[str, Any]]:
    return [dict(t) for t in (_DEFAULT_TARGETS if raw is None else raw) if isinstance(t, dict) and t.get("host")]


def _where(target: dict[str, Any]) -> tuple[str, int]:
    """443 is what every target gets that nobody chose a port for, so it is pinged like the devices."""
    try:
        port = int(target.get("port") or 443)
    except (TypeError, ValueError):
        port = 443
    return str(target["host"]).strip(), 0 if port == 443 else port


def _with_figures(targets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The newest figures, whichever card measured them. After a restart the ones from the file stay."""
    for t in targets:
        kept = _kept(*_where(t))
        if kept:
            when = datetime.datetime.fromtimestamp(kept[-1][0], datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
            t.update(stats([ms for _, ms, _ in kept]), ms=kept[-1][1], lastCheck=when)
    return targets


def list_targets(data_dir: Path) -> dict[str, Any]:
    return {"ok": True, "targets": _with_figures(_rows(read_json(_file(data_dir), None, list)))}


def save_target(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    host = str(body.get("host") or "").strip()
    if not re.fullmatch(HOST_RE, host):
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
    entry = {
        "id": str(body.get("id") or "").strip()[:64] or f"pm-{uuid.uuid4().hex[:8]}",
        "name": (str(body.get("name") or "").strip() or host)[:48],
        "host": host,
        "port": int(number_between("port", body.get("port") or 443, 1, 65535)),
        "region": str(body.get("region") or "").strip()[:32],
    }
    with _FILE_LOCK:
        targets = [t for t in _rows(load_json(_file(data_dir), None, list)) if t.get("id") != entry["id"]]
        write_json(_file(data_dir), [*targets, entry][-MAX_SAVED_TARGETS:])
    return list_targets(data_dir)


def delete_target(data_dir: Path, target_id: str) -> dict[str, Any]:
    with _FILE_LOCK:
        write_json(_file(data_dir), [t for t in _rows(load_json(_file(data_dir), None, list)) if t.get("id") != target_id])
    return list_targets(data_dir)


def run_targets(data_dir: Path) -> dict[str, Any]:
    measure([(*_where(t), 3) for t in _rows(read_json(_file(data_dir), None, list))])
    with _FILE_LOCK:  # read again: somebody may have added or removed one meanwhile
        targets = _with_figures(_rows(load_json(_file(data_dir), None, list)))
        write_json(_file(data_dir), targets)
    return {"ok": True, "targets": targets, "checkedAt": now_iso()}


# ── Mesh test ───────────────────────────────────────────────────────────────

def run_mesh(targets: list[Any], samples: int = 3) -> list[dict[str, Any]]:
    """Up to 64 devices at the same time, 1 to 5 samples each. The figures are those of this run only."""
    samples = max(1, min(5, samples))
    clean = [{**t, "ip": str(t["ip"]).strip()} for t in targets
             if isinstance(t, dict) and re.fullmatch(HOST_RE, str(t.get("ip") or "").strip())][:MAX_MESH_TARGETS]
    run = measure([(t["ip"], 0, samples) for t in clean])
    return [{"id": str(t.get("id") or t["ip"]), "label": str(t.get("label") or t["ip"]), "ip": t["ip"],
             **stats(run[(t["ip"], 0)]), "online": any(v is not None for v in run[(t["ip"], 0)])} for t in clean]


def _route_live(req: Any) -> None:
    req.send(200, live_matrix(req.settings(), req.topology()))


def _route_targets_get(req: Any) -> None:
    req.send(200, list_targets(req.data_dir))


def _route_targets_post(req: Any) -> None:
    req.send(200, save_target(req.data_dir, req.body()))


def _route_targets_delete(req: Any) -> None:
    req.send(200, delete_target(req.data_dir, str(req.body().get("id") or "")))


def _route_targets_run(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, run_targets(req.data_dir))


def _route_mesh(req: Any) -> None:
    body = req.body(allow_empty=True)
    targets = body.get("targets")
    if not isinstance(targets, list) or not targets:
        is_wan_node = req.service("is_wan_node")
        targets = [{"id": n.get("id"), "label": n.get("label") or node_ips(n)[0], "ip": node_ips(n)[0]}
                   for n in req.topology().get("nodes") or [] if node_ips(n) and not is_wan_node(n)]
    results = run_mesh(targets, samples=int(number_between("samples", body.get("samples") or 3, 1, 5)))
    req.send(200, {"ok": True, "results": results, "total": len(targets)})


def _tcp_or_ping_check(host: str, port: int = 80, timeout: float = 1.5) -> bool:
    if not host:
        return False
    try:
        with socket.create_connection((host, max(1, min(65535, int(port or 80)))), timeout=timeout):
            return True
    except OSError:
        return False


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v38/ping-matrix",        _route_live,           None),
    ("GET",  "/api/v46/ping-matrix",        _route_targets_get,    "stats"),
    ("POST", "/api/v46/ping-matrix",        _route_targets_post,   "stats"),
    ("POST", "/api/v46/ping-matrix/delete", _route_targets_delete, "stats"),
    ("POST", "/api/v46/ping-matrix/run",    _route_targets_run,    "stats"),
    ("POST", "/api/v24/perf/mesh-ping",     _route_mesh,           None),

]