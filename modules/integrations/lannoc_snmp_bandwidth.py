"""SNMP IF-MIB interface bandwidth and error counter polling."""
from __future__ import annotations

import threading
import time
from typing import Any

from lannoc_common import KeyedError
from lannoc_common import validate_ipv4
import snmp_client

_IF = "1.3.6.1.2.1.2.2.1."  # ifTable
_IFX = "1.3.6.1.2.1.31.1.1.1."  # ifXTable: 64-bit counters, and speeds above 4 Gbit/s

_SNMP_BW_PREV: dict[tuple[str, str, str], tuple[float, int, int]] = {}  # (address, port, "in" / "out") -> (when, count, bits)
_SNMP_BW_LOCK = threading.Lock()


def _mbps(key: tuple[str, str, str], ts: float, count: int, bits: int, speed_bps: int) -> float | None:
    """The speed since the last reading, or None when the two readings don't tell it."""
    prev = _SNMP_BW_PREV.get(key)
    _SNMP_BW_PREV[key] = (ts, count, bits)
    if not prev or prev[2] != bits or ts <= prev[0]:
        return None
    sec, diff = ts - prev[0], count - prev[1]
    if bits == 32:
        if speed_bps * sec / 8 >= 2 ** 32:  # enough time to start over without anybody seeing it
            return None
        if diff < 0:
            diff += 2 ** 32
            if speed_bps and diff * 8 / sec > speed_bps * 1.1:  # the device restarted
                return None
    if diff < 0:  # the device restarted
        return None
    return round(diff * 8 / (sec * 1_000_000), 3)


def fetch_snmp_bandwidth(raw_ip: str, community: str = "public", port: int = 161) -> dict[str, Any]:
    """The ports of a device over SNMP (IF-MIB), with the speed since the last time somebody asked."""
    ip_norm = validate_ipv4(raw_ip)
    comm = str(community or "public").strip() or "public"

    bulk = True

    def column(oid: str) -> tuple[dict[str, Any], float]:
        nonlocal bulk
        rows: list[tuple[str, Any]] = []
        if bulk:
            try:
                rows = snmp_client.snmp_bulk_walk(ip_norm, oid, community=comm, port=port, timeout=2.0)
            except TimeoutError:  # some small devices only know the older, slower question
                bulk = False
        if not bulk:
            rows = snmp_client.snmp_walk(ip_norm, oid, community=comm, port=port, timeout=2.0, max_rows=512)
        return {str(o).rsplit(".", 1)[-1]: val for o, val in rows}, time.monotonic()

    try:
        names, _ = column(_IF + "2")
        speeds, _ = column(_IF + "5")
        fast_speeds, _ = column(_IFX + "15")
        counts = {way: (column(_IFX + big), column(_IF + small)) for way, big, small in (("in", "6", "10"), ("out", "10", "16"))}
        in_err, _ = column(_IF + "14")
        out_err, _ = column(_IF + "20")
    except OSError as exc:
        raise KeyedError("snmpErrNoAnswer", f"{ip_norm} did not answer over SNMP. Check the address, that SNMP is switched on there, and the community and version.",
                         {"host": ip_norm}) from exc

    def number(rows: dict[str, Any], idx: str) -> int:
        return rows[idx] if isinstance(rows.get(idx), int) else 0

    interfaces: list[dict[str, Any]] = []
    with _SNMP_BW_LOCK:
        for idx, name in names.items():
            speed_bps = number(fast_speeds, idx) * 1_000_000 or number(speeds, idx)
            rate: dict[str, float | None] = {}
            for way, ((big, big_ts), (small, small_ts)) in counts.items():
                key = (ip_norm, idx, way)
                if isinstance(big.get(idx), int):
                    rate[way] = _mbps(key, big_ts, big[idx], 64, speed_bps)
                elif isinstance(small.get(idx), int):
                    rate[way] = _mbps(key, small_ts, small[idx], 32, speed_bps)
                else:
                    rate[way] = None
            known = [r for r in rate.values() if r is not None]
            interfaces.append({
                "index": idx,
                "name": str(name),
                "speedMbps": round(speed_bps / 1_000_000, 1) if speed_bps else None,
                "rxMbps": rate["in"],
                "txMbps": rate["out"],
                "utilPct": round(min(100.0, max(known) * 1_000_000 / speed_bps * 100.0), 1) if known and speed_bps else None,
                "inErrors": number(in_err, idx),
                "outErrors": number(out_err, idx),
            })
    return {"ok": True, "ip": ip_norm, "interfaces": interfaces}


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

def route_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, fetch_snmp_bandwidth(
        str(body.get("ip") or ""),
        str(body.get("community") or "public"),
        int(body.get("port") or 161),
    ))


ROUTES = [
    ("POST", "/api/noc/snmp-bandwidth", route_post, "stats"),
]
