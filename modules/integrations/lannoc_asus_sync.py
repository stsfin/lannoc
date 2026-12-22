"""Z9 Control Center: the home / office router card's API routes (/api/asus-*).

Status, live figures (one answer or a stream), Test and Sync of the router set up in Settings: an ASUS router with AiMesh
(asus_client.py) or, by "routerType", UniFi, OPNsense, pfSense, Omada or FRITZ!Box (lannoc_alt_router.py). A sync merges the
router's clients, leases and traffic into the map.

The router client, its last-known status and apply_asus_snapshot() stay in serve_map, because Settings and the scan use them
too: the "home_router" service hands them over. Sign-in and the admin check of the POST routes run in serve_map before the
router (the one in lannoc_router.py).
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

from asus_client import AsusConfig
import lannoc_alert_followup
from lannoc_alt_router import fetch_alt_router_sync
from lannoc_ops import diff_golden_baseline

BRANDS = {"asus": "ASUS", "unifi": "UniFi", "opnsense": "OPNsense", "pfsense": "pfSense", "omada": "TP-Link Omada", "fritzbox": "FRITZ!Box"}
_LIVE_CACHE_SEC = 1.5  # viewers of the live figures share one request to the router

_live_fetch_lock = threading.Lock()
_live_cache_lock = threading.Lock()
_live_ts = 0.0
_live_payload: dict[str, Any] | None = None


def router_type(settings: dict[str, Any]) -> str:
    """The brand chosen on the router card: a key of BRANDS, "asus" when none or an unknown one is saved."""
    saved = settings.get("asus")
    rt = str((saved if isinstance(saved, dict) else {}).get("routerType") or "asus").strip().lower()
    return rt if rt in BRANDS else "asus"


def clean_router_type(value: Any) -> str:
    """The brand from a settings save; raises ValueError for one that is not supported."""
    rt = str(value or "asus").strip().lower()
    if rt not in BRANDS:
        raise ValueError(f"Unsupported router type: {rt}")
    return rt


def forget_live() -> None:
    """After a settings change: the next live request asks the router again."""
    global _live_ts, _live_payload
    with _live_cache_lock:
        _live_ts, _live_payload = 0.0, None


def _cached_live() -> dict[str, Any] | None:
    with _live_cache_lock:
        return _live_payload if _live_payload is not None and time.monotonic() - _live_ts < _LIVE_CACHE_SEC else None


def live_payload(req: Any) -> dict[str, Any]:
    global _live_ts, _live_payload
    rt = req.service("home_router")
    asus, last, hist = rt["client"], rt["status"], req.service("history")
    if not asus or not asus.is_configured:
        return {"ok": False, "configured": False, "platform": sys.platform, "error": "ASUS router not configured"}
    if router_type(req.settings()) != "asus":  # never try the ASUS sign-in on another brand's router
        return {"ok": False, "configured": False, "platform": sys.platform, "error": "Live figures are only available for ASUS routers.",
                "error_key": "routerLiveAsusOnly"}
    hit = _cached_live()
    if hit:
        return hit
    with _live_fetch_lock:
        hit = _cached_live()  # someone else asked while this one waited
        if hit:
            return hit
        try:
            live = asus.fetch_live_stats()
            last.update({"connected": True, "lastError": None})
            hist.record_telemetry(live)
            payload = {"ok": True, "configured": True, "live": live, "history": hist.get_telemetry()}
            with _live_cache_lock:
                _live_ts, _live_payload = time.monotonic(), payload
            return payload
        except Exception as exc:
            last.update({"connected": False, "lastError": str(exc)})
            return {"ok": False, "configured": True, "platform": sys.platform, "error": str(exc)}


def _now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _stamp_and_save(req: Any, topo: dict[str, Any], now_iso: str) -> int:
    meta = topo.setdefault("meta", {})
    meta["scannedAt"] = now_iso
    meta["version"] = int(meta.get("version") or 1) + 1
    req.service("save_topology")(topo)
    return meta["version"]


def merge_alt_router(topo: dict[str, Any], res: dict[str, Any], now_iso: str, normalize_mac: Any) -> tuple[int, set[str]]:
    """Puts the clients, leases and WAN traffic of a UniFi, OPNsense, ... router on the map; returns how many clients were
    matched, and the ids of their devices."""
    nodes = [n for n in topo.get("nodes", []) if isinstance(n, dict)]
    by_mac: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, dict[str, Any]] = {}
    for n in nodes:
        for m in [n.get("mac"), *(n.get("macs") or [])]:
            nm = normalize_mac(m or "")
            if nm:
                by_mac[nm] = n
        for ip in n.get("ips") or []:
            if ip:
                by_ip[str(ip).strip()] = n

    def find(item: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        ip = str(item.get("ip") or "").strip()
        return by_mac.get(normalize_mac(item.get("mac") or "")) or (by_ip.get(ip) if ip else None), ip

    matched, ids = 0, set()
    for c in res.get("clients") or []:
        node, cip = find(c)
        if not node:
            continue
        matched += 1
        ids.add(str(node.get("id") or ""))
        node["online"] = True
        node["lastSeen"] = now_iso
        if c.get("rssi") is not None:
            node["rssi"] = c["rssi"]
        if c.get("hostname") and not node.get("dhcpHostname"):
            node["dhcpHostname"] = c["hostname"]
        if cip and cip not in (node.get("ips") or []):
            node.setdefault("ips", []).append(cip)
    for lease in res.get("leases") or []:
        node, _ = find(lease)
        if node:
            node["dhcpStatic"] = bool(lease.get("static"))
            if lease.get("hostname") and not node.get("dhcpHostname"):
                node["dhcpHostname"] = lease["hostname"]
    wan = res.get("wan") or {}
    gw = next((n for n in nodes if n.get("category") == "router"), None)
    if gw:
        for key, field in (("rxMbps", "wanRxMbps"), ("txMbps", "wanTxMbps")):
            if wan.get(key) is not None:
                gw[field] = wan[key]
    return matched, ids


def read_alt_router(rt: dict[str, Any], brand: str, topo: dict[str, Any], now_iso: str) -> dict[str, Any]:
    """Reads a UniFi, OPNsense, ... router and merges it into topo, for the sync and the scan. Adds "matched", "ids" and
    "router" to the router's answer, or gives its {"ok": False, "error"}; the status follows. Raises what the connection
    raises."""
    cfg, last = rt["client"].cfg, rt["status"]
    try:
        res = fetch_alt_router_sync(brand, cfg.host, cfg.port, cfg.https, cfg.verify_ssl, cfg.user, cfg.password)
    except Exception as exc:
        last.update({"connected": False, "lastError": str(exc)})
        raise
    if not res.get("ok"):
        last.update({"connected": False, "lastError": str(res.get("error") or "")})
        return res
    matched, ids = merge_alt_router(topo, res, now_iso, rt["normalize_mac"])
    wan = res.get("wan") or {}
    router = {"model": BRANDS[brand], "wanRxMbps": wan.get("rxMbps"), "wanTxMbps": wan.get("txMbps")}
    last.update({"connected": True, "lastError": None, "lastSyncAt": now_iso, "router": router})
    return {**res, "matched": matched, "ids": ids, "router": router}


def _sync_alt_router(req: Any, brand: str) -> dict[str, Any]:
    rt = req.service("home_router")
    if not rt["client"] or not rt["client"].cfg.host:
        return {"ok": False, "configured": False, "error": f"{BRANDS[brand]}: enter the router's address in Settings first."}
    with req.service("scan_lock"):
        t0 = time.monotonic()
        topo = req.topology()
        now_iso = _now_iso()
        res = read_alt_router(rt, brand, topo, now_iso)
        if not res.get("ok"):
            return res
        version = _stamp_and_save(req, topo, now_iso)
        nodes = [n for n in topo.get("nodes", []) if isinstance(n, dict)]
        return {
            "ok": True,
            "configured": True,
            # the same fields as an ASUS sync: the page shows both the same way
            "syncedAt": now_iso,
            "durationMs": int((time.monotonic() - t0) * 1000),
            "version": version,
            "online": sum(1 for n in nodes if n.get("online") is True),
            "offline": sum(1 for n in nodes if n.get("online") is False),
            "matchedClients": res["matched"],
            "roamed": [],
            "ipChanges": [],
            "newMacs": req.service("new_macs")[0](),
            "router": res["router"],
            "topology": topo,
            "routerType": brand,
            "matched": res["matched"],
            "clientCount": len(res.get("clients") or []),
            "apCount": len(res.get("aps") or []),
            "leasesCount": len(res.get("leases") or []),
        }


def _alert_baseline_drift(req: Any, topo: dict[str, Any], now_iso: str) -> None:
    if not (req.service("alert_settings").get("onBaselineDrift") or lannoc_alert_followup.wants(req.settings(), "drift")):
        return
    try:
        base_path = str(Path(req.topology_path()).parent / "baseline.json")
        if os.path.exists(base_path):
            diff = diff_golden_baseline(base_path, topo)
            miss_n, add_n, miss_l = (len(diff.get(k) or []) for k in ("missingNodes", "addedNodes", "missingLinks"))
            if miss_n or add_n or miss_l:
                req.service("alerts").notify("baseline_drift", "baseline", "Golden Baseline Drift",
                                             f"{miss_n} missing node(s), {add_n} added node(s), {miss_l} missing link(s)", now_iso)
    except Exception:
        pass


def _remember_new_macs(req: Any, found: list[dict[str, Any]], now_iso: str) -> None:
    """Adds unknown clients to the "new devices" list, the history (once each) and the alerts."""
    get, put = req.service("new_macs")
    known = {d["mac"]: d for d in get() if d.get("mac")}
    before = set(known)
    for item in found:
        mac = item.get("mac") or ""
        if not mac:
            continue
        known[mac] = item
        label, vendor = item.get("hostname") or mac, item.get("vendor") or "Unknown"
        if mac not in before:
            req.service("history").add_event("new_mac", mac, label, f"{mac} · {vendor}", now_iso, persist=False)
        req.service("alerts").notify("new_mac", mac, label, f"Unknown MAC {mac} ({vendor}, IP {', '.join(item.get('ips') or []) or 'n/a'})", now_iso)
    put(list(known.values()))


def run_sync(req: Any) -> dict[str, Any]:
    """A live sync with the router set up in Settings."""
    brand = router_type(req.settings())
    if brand != "asus":
        return _sync_alt_router(req, brand)
    rt, hist = req.service("home_router"), req.service("history")
    asus, last = rt["client"], rt["status"]
    if not asus or not asus.is_configured:
        return {"ok": False, "configured": False, "error": "ASUS router not configured (set ASUS_HOST, ASUS_USER, ASUS_PASS in .env)"}
    with req.service("scan_lock"):
        t0 = time.monotonic()
        topo = req.topology()
        was_offline = {str(n["id"]) for n in topo.get("nodes", []) if isinstance(n, dict) and n.get("id") and n.get("online") is False}
        now_iso = _now_iso()
        try:
            snap = asus.fetch_snapshot()
        except Exception as exc:
            last.update({"connected": False, "lastError": str(exc)})
            raise
        seen_ids: set[str] = set()
        res = rt["apply"](topo, snap, now_iso, seen_ids=seen_ids)
        nodes = [n for n in topo.get("nodes", []) if isinstance(n, dict)]
        for n in nodes:
            nid = str(n.get("id") or "")
            if nid in seen_ids and nid in was_offline:
                hist.add_event("online", nid, n.get("label", nid), "Online (ASUS sync)", now_iso, persist=False)
        version = _stamp_and_save(req, topo, now_iso)
        _alert_baseline_drift(req, topo, now_iso)
        if res["newMacs"]:
            _remember_new_macs(req, res["newMacs"], now_iso)
        hist.flush()
        duration_ms = int((time.monotonic() - t0) * 1000)
        req.service("log")(f"ASUS sync v{version} done in {duration_ms}ms: {res['matchedClients']} matched, {len(res['roamed'])} roamed, "
                           f"{len(res['newMacs'])} new MAC(s)")
        return {
            "ok": True,
            "configured": True,
            "syncedAt": now_iso,
            "durationMs": duration_ms,
            "version": version,
            "online": sum(1 for n in nodes if n.get("online") is True),
            "offline": sum(1 for n in nodes if n.get("online") is False),
            "matchedClients": res["matchedClients"],
            "roamed": res["roamed"],
            "ipChanges": res["ipChanges"],
            "newMacs": req.service("new_macs")[0](),
            "router": res["router"],
            "topology": topo,
        }


def _route_status(req: Any) -> None:
    rt = req.service("home_router")
    asus, last = rt["client"], rt["status"]
    req.send(200, {
        "ok": True,
        "configured": bool(asus and asus.is_configured),
        "host": asus.cfg.host if asus else "",
        "autoRoam": bool(asus and asus.cfg.auto_roam),
        "routerType": router_type(req.settings()),
        "connected": bool(last.get("connected")),
        "lastSyncAt": last.get("lastSyncAt"),
        "lastError": last.get("lastError"),
        "router": last.get("router"),
    })


def _route_live(req: Any) -> None:
    req.send(200, live_payload(req))


def _route_stream(req: Any) -> None:
    """The live figures as Server-Sent Events, until the viewer leaves or the server stops."""
    http, stop = req.http, req.service("stop_event")
    gone = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError, ValueError)
    http.close_connection = True
    try:
        http.send_response(200)
        for k, v in (("Content-Type", "text/event-stream"), ("Cache-Control", "no-cache"), ("Connection", "keep-alive"), ("X-Accel-Buffering", "no")):
            http.send_header(k, v)
        http._send_cors_headers()
        http.end_headers()
        while not stop.is_set():
            http.wfile.write(f"event: stats\ndata: {json.dumps(live_payload(req), ensure_ascii=False)}\n\n".encode("utf-8"))
            http.wfile.flush()
            if stop.wait(timeout=max(2, min(30, req.service("live_poll_seconds")))):
                break
    except gone:
        return


def _route_sync(req: Any) -> None:
    try:
        req.send_result(run_sync(req))
    except Exception as exc:
        req.service("log")(f"ASUS sync error: {exc}")
        req.send(500, {"ok": False, "configured": True, "error": str(exc)})


def _route_test(req: Any) -> None:
    asus = req.service("home_router")["client"]
    if not asus:
        req.send(400, {"ok": False, "error": "ASUS client module is unavailable"})
        return
    body = req.body(allow_empty=True)
    inc = body["asus"] if isinstance(body.get("asus"), dict) else body
    cur = asus.cfg
    https = bool(inc["https"]) if "https" in inc else cur.https
    port = cur.port
    if "port" in inc:
        try:
            port = int(inc["port"])
        except (TypeError, ValueError):
            port = 0
        port = port if 1 <= port <= 65535 else (8443 if https else 80)
    typed_pw = "" if inc.get("password") is None else str(inc["password"])
    brand = clean_router_type(inc["routerType"]) if inc.get("routerType") else router_type(req.settings())
    cfg = AsusConfig(
        host=str(inc["host"] or "").strip() if "host" in inc else cur.host,
        https=https,
        port=port,
        verify_ssl=bool(inc["verifySsl"]) if "verifySsl" in inc else cur.verify_ssl,
        user=(str(inc["user"] or "").strip() or "admin") if "user" in inc else cur.user,
        password="" if inc.get("clearPassword") is True else (typed_pw or cur.password),
        timeout_sec=cur.timeout_sec,
        auto_roam=bool(inc["autoRoam"]) if "autoRoam" in inc else cur.auto_roam,
    )
    if brand == "asus":
        req.send(200, asus.test_connection(cfg))
        return
    if not cfg.host:
        req.send(400, {"ok": False, "error": f"{BRANDS[brand]}: enter the router's address in Settings first."})
        return
    # The full read, without the map: it signs in, so a wrong password shows here and not at the first sync.
    res = fetch_alt_router_sync(brand, cfg.host, cfg.port, cfg.https, cfg.verify_ssl, cfg.user, cfg.password)
    if res.get("ok"):
        res = {"ok": True, "routerType": brand, "model": BRANDS[brand], "clientCount": len(res.get("clients") or []),
               "apCount": len(res.get("aps") or []), "leasesCount": len(res.get("leases") or [])}
    req.send_result(res)


def _route_new_devices(req: Any) -> None:
    req.send(200, {"ok": True, "newMacs": req.service("new_macs")[0]()})


ROUTES = [
    ("GET", "/api/asus-status", _route_status, None),
    ("GET", "/api/asus-live", _route_live, None),
    ("GET", "/api/asus-stream", _route_stream, None),
    ("POST", "/api/asus-sync", _route_sync, None),
    ("POST", "/api/asus-test", _route_test, None),
    ("GET", "/api/new-devices", _route_new_devices, None),
]
