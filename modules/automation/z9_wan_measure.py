"""Z9 Control Center — measure the internet line: speed both ways, and latency at rest and under load.

The test runs against the public speed test of Cloudflare, which allows each address only so much per hour: a run therefore
moves at most 160 MB each way. Several connections move data at once, and only the steady part counts, as setting up the
connections and TCP's slow start say nothing about the line. (The first version timed one download of 8 MB, start-up
included, and showed about a tenth of a 2 Gbit/s line.)
"""
from __future__ import annotations

import http.client
import socket
import ssl
import statistics
import threading
import time
from typing import Any, Callable

HOST, PORT = "speed.cloudflare.com", 443
STREAMS = 8
MAX_SEC = 5.0  # a slow line stops here, a fast one when a connection has moved its share
SHARE_BYTES = 20_000_000  # what one connection moves at most
_CHUNK = 256 * 1024
_HEADERS = {"User-Agent": "Z9-Control-Center-Speedtest/2.0"}


def _connect(address: str, timeout: float) -> http.client.HTTPConnection:
    """A connection to the test server at an address that is looked up already."""
    conn = http.client.HTTPSConnection(HOST, PORT, timeout=timeout, context=ssl.create_default_context())
    conn._create_connection = lambda _where, *rest, **kw: socket.create_connection((address, PORT), *rest, **kw)  # type: ignore[attr-defined]
    return conn


def _rtt_ms(address: str, timeout: float = 2.0) -> float | None:
    t0 = time.perf_counter()
    try:
        with socket.create_connection((address, PORT), timeout=timeout):
            return (time.perf_counter() - t0) * 1000.0
    except OSError:
        return None


class LimitReached(OSError):
    """The test server refuses more data for now (HTTP 429)."""


class _Meter:
    """Bytes moved by all connections of one direction."""

    def __init__(self) -> None:
        self.stop = threading.Event()
        self.moved = [0] * STREAMS
        self.finished = threading.Event()  # a connection has moved its whole share
        self.errors: list[OSError] = []


def _check(resp: http.client.HTTPResponse) -> None:
    if resp.status == 429:
        raise LimitReached("HTTP 429")
    if resp.status != 200:
        raise OSError(f"HTTP {resp.status}")


def _download(conn: http.client.HTTPConnection, meter: _Meter, slot: int) -> None:
    conn.request("GET", f"/__down?bytes={SHARE_BYTES}", headers=_HEADERS)
    resp = conn.getresponse()
    _check(resp)
    while not meter.stop.is_set():
        got = resp.read1(_CHUNK)
        if not got:
            break
        meter.moved[slot] += len(got)


def _upload(conn: http.client.HTTPConnection, meter: _Meter, slot: int) -> None:
    conn.putrequest("POST", "/__up")
    for name, value in {**_HEADERS, "Content-Type": "application/octet-stream", "Content-Length": str(SHARE_BYTES)}.items():
        conn.putheader(name, value)
    conn.endheaders()
    piece = b"0" * (64 * 1024)
    try:
        while meter.moved[slot] < SHARE_BYTES and not meter.stop.is_set():
            part = piece[:SHARE_BYTES - meter.moved[slot]]
            conn.send(part)
            meter.moved[slot] += len(part)
    except ConnectionError:  # refused before everything was sent: the answer says why
        _check(conn.getresponse())
        raise
    if not meter.stop.is_set():
        _check(conn.getresponse())


def steady_mbps(samples: list[tuple[float, int]]) -> float:
    """Mbit/s of the last two thirds of [(second, bytes so far), …]: the first third is start-up.
    When everything had moved by then, on a very fast line, the whole run counts."""
    if len(samples) < 2:
        return 0.0
    end_at, end_bytes = samples[-1]
    at, had = next((s for s in samples if s[0] >= end_at / 3.0), samples[0])
    if had >= end_bytes:
        at, had = samples[0]
    return round((end_bytes - had) * 8.0 / ((end_at - at) * 1_000_000.0), 2) if end_at > at else 0.0


def _throughput(direction: Callable[..., None], address: str) -> tuple[float, int]:
    """(Mbit/s, bytes moved) of one direction. Raises OSError when nothing could be measured."""
    meter = _Meter()
    open_now: list[http.client.HTTPConnection] = []

    def work(slot: int) -> None:
        conn = _connect(address, timeout=10.0)
        open_now.append(conn)
        try:
            direction(conn, meter, slot)
            if meter.moved[slot] >= SHARE_BYTES:
                meter.finished.set()
        except (OSError, http.client.HTTPException, ValueError, AttributeError) as exc:
            if not meter.stop.is_set():
                meter.errors.append(exc if isinstance(exc, OSError) else OSError(str(exc) or type(exc).__name__))
        finally:
            conn.close()

    threads = [threading.Thread(target=work, args=(i,), daemon=True) for i in range(STREAMS)]
    t0 = time.perf_counter()
    for th in threads:
        th.start()
    samples = [(0.0, 0)]
    # Measured until the first connection is done: after that fewer of them fill the line.
    while samples[-1][0] < MAX_SEC and not meter.finished.wait(0.02) and any(th.is_alive() for th in threads):
        samples.append((time.perf_counter() - t0, sum(meter.moved)))
    samples.append((time.perf_counter() - t0, sum(meter.moved)))
    meter.stop.set()
    for conn in list(open_now):  # wakes a connection that waits for data
        try:
            if conn.sock is not None:
                conn.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
    for th in threads:
        th.join(timeout=2.0)
    mbps = steady_mbps(samples)
    if len(meter.errors) > STREAMS // 2 or mbps <= 0:
        raise next((e for e in meter.errors if isinstance(e, LimitReached)), None) or (meter.errors or [OSError("no data")])[0]
    return mbps, sum(meter.moved)


def measure_line() -> dict[str, Any]:
    """{"ok", "down_mbps", "up_mbps", "idle_ms", "loaded_ms", "bloat_ms", "jitter_ms", "bytes", "method"} or {"ok": False, "error"}."""
    try:
        # Looked up once: a DNS answer is no part of the latency.
        address = socket.getaddrinfo(HOST, PORT, type=socket.SOCK_STREAM)[0][4][0]
    except OSError:
        address = ""
    idle = [r for r in (_rtt_ms(address) for _ in range(8)) if r is not None] if address else []
    if not idle:
        return {"ok": False, "error": "Unable to reach WAN speedtest endpoint (offline or firewall blocked)"}
    idle_ms = round(statistics.median(idle), 1)
    steps = [abs(b - a) for a, b in zip(idle, idle[1:])]

    loaded: list[float] = []
    done = threading.Event()

    def watch_latency() -> None:
        while not done.wait(0.25):
            r = _rtt_ms(address)
            if r is not None:
                loaded.append(r)

    watcher = threading.Thread(target=watch_latency, daemon=True)
    watcher.start()
    try:
        down_mbps, down_bytes = _throughput(_download, address)
        up_mbps, up_bytes = _throughput(_upload, address)
    except LimitReached:
        return {"ok": False, "error_key": "speedErrLimit",
                "error": "The test server of Cloudflare allows only so much data per hour, and that is used up. Try again in an hour, or use your own Speedtest Tracker."}
    except OSError as exc:
        return {"ok": False, "error": f"Speedtest transfer failed: {str(exc)[:160]}"}
    finally:
        done.set()
        watcher.join(timeout=3.0)
    loaded_ms = round(statistics.median(loaded), 1) if loaded else None
    return {
        "ok": True,
        "down_mbps": down_mbps,
        "up_mbps": up_mbps,
        "idle_ms": idle_ms,
        "loaded_ms": loaded_ms,
        "bloat_ms": None if loaded_ms is None else round(max(0.0, loaded_ms - idle_ms), 1),
        "jitter_ms": round(sum(steps) / len(steps), 1) if steps else 0.0,
        "bytes": down_bytes + up_bytes,
        "method": "steady",
    }
