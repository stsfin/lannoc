"""SNMP IF-MIB interface bandwidth and error counter polling."""
from __future__ import annotations

import threading
import time
from typing import Any

from lannoc_ops import validate_ipv4

_SNMP_BW_PREV: dict[tuple[str, str], dict[str, Any]] = {}
_SNMP_BW_LOCK = threading.Lock()


def fetch_snmp_bandwidth(raw_ip: str, community: str = "public", port: int = 161) -> dict[str, Any]:
    """Query IF-MIB (ifDescr, ifSpeed, ifInOctets, ifOutOctets, ifInErrors, ifOutErrors) and compute Mbps."""
    ip_norm = validate_ipv4(raw_ip)
    try:
        from snmp_client import snmp_walk  # type: ignore
    except Exception as exc:
        return {"ok": False, "error": f"snmp_client unavailable: {exc}"}

    comm = str(community or "public").strip() or "public"
    now = time.monotonic()
    try:
        descrs = snmp_walk(ip_norm, "1.3.6.1.2.1.2.2.1.2", community=comm, port=port, timeout=2.0)
        speeds = snmp_walk(ip_norm, "1.3.6.1.2.1.2.2.1.5", community=comm, port=port, timeout=2.0)
        in_oct = snmp_walk(ip_norm, "1.3.6.1.2.1.2.2.1.10", community=comm, port=port, timeout=2.0)
        out_oct = snmp_walk(ip_norm, "1.3.6.1.2.1.2.2.1.16", community=comm, port=port, timeout=2.0)
        in_err = snmp_walk(ip_norm, "1.3.6.1.2.1.2.2.1.14", community=comm, port=port, timeout=2.0)
        out_err = snmp_walk(ip_norm, "1.3.6.1.2.1.2.2.1.20", community=comm, port=port, timeout=2.0)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    def _by_idx(rows: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for oid, val in rows or []:
            idx = str(oid).rsplit(".", 1)[-1]
            out[idx] = val
        return out

    d_map = _by_idx(descrs)
    sp_map = _by_idx(speeds)
    in_map = _by_idx(in_oct)
    out_map = _by_idx(out_oct)
    ie_map = _by_idx(in_err)
    oe_map = _by_idx(out_err)

    interfaces: list[dict[str, Any]] = []
    with _SNMP_BW_LOCK:
        for idx, name in d_map.items():
            try:
                cur_in = int(in_map.get(idx, 0) or 0)
                cur_out = int(out_map.get(idx, 0) or 0)
                speed_bps = int(sp_map.get(idx, 0) or 0)
                ie = int(ie_map.get(idx, 0) or 0)
                oe = int(oe_map.get(idx, 0) or 0)
            except Exception:
                continue
            key = (ip_norm, idx)
            prev = _SNMP_BW_PREV.get(key)
            rx_mbps = None
            tx_mbps = None
            util_pct = None
            if prev and now > prev["ts"]:
                dt = now - prev["ts"]
                din = cur_in - prev["in"]
                dout = cur_out - prev["out"]
                if din < 0:
                    din += 2 ** 32
                if dout < 0:
                    dout += 2 ** 32
                rx_mbps = round((din * 8) / (dt * 1_000_000), 3)
                tx_mbps = round((dout * 8) / (dt * 1_000_000), 3)
                if speed_bps > 0:
                    peak_bps = max(din, dout) * 8 / dt
                    util_pct = round(min(100.0, (peak_bps / speed_bps) * 100.0), 1)
            _SNMP_BW_PREV[key] = {"ts": now, "in": cur_in, "out": cur_out}
            interfaces.append({
                "index": idx,
                "name": str(name),
                "speedMbps": round(speed_bps / 1_000_000, 1) if speed_bps else None,
                "rxMbps": rx_mbps,
                "txMbps": tx_mbps,
                "utilPct": util_pct,
                "inErrors": ie,
                "outErrors": oe,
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
