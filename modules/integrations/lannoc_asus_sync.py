"""Z9 Control Center: the home / office router card's API routes (/api/asus-*).

Status, live figures (one answer or a stream), Test and Sync of the router set up in Settings: an ASUS router with AiMesh
(asus_client.py) or, by "routerType", UniFi, OPNsense, pfSense, Omada or FRITZ!Box (lannoc_alt_router.py). A sync reads the
router and then, under the scan lock, merges its clients, leases and traffic into the map, the same way for every brand.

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
from lannoc_alt_router import BRANDS, as_snapshot, fetch_alt_router_sync
from lannoc_client_sync import failed, not_set_up, problem, test_secret
from lannoc_common import KeyedError
from lannoc_ops import diff_golden_baseline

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
        return {"ok": False, "configured": False, "platform": sys.platform, "error": "No router is set up yet. Add it in Settings.",
                "error_key": "routerNotSetUp"}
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
            last.update({"connected": True, "lastError": None, "lastProblems": []})
            hist.record_telemetry(live)
            payload = {"ok": True, "configured": True, "live": live, "history": hist.get_telemetry()}
            with _live_cache_lock:
                _live_ts, _live_payload = time.monotonic(), payload
            return payload
        except Exception as exc:
            failed(last, exc)
            return {"ok": False, "configured": True, "platform": sys.platform, **problem(exc)}


def _now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _stamp_and_save(req: Any, topo: dict[str, Any], now_iso: str) -> int:
    meta = topo.setdefault("meta", {})
    meta["scannedAt"] = now_iso
    meta["version"] = int(meta.get("version") or 1) + 1
    req.service("save_topology")(topo)
    return meta["version"]


def is_ready(client: Any) -> bool:
    return bool(client and client.is_configured)


def read_router(rt: dict[str, Any], brand: str, now_iso: str, *, by_user: bool = False) -> dict[str, Any]:
    """The router's answer for rt["apply"](), whatever its brand. On an error the status says so and the error goes on.
    by_user: a password that the router refused before is tried once more."""
    client = rt["client"]
    try:
        if brand == "asus":
            if by_user:
                client.forget_refusal()
            return client.fetch_snapshot()
        cfg = client.cfg
        return as_snapshot(brand, fetch_alt_router_sync(brand, cfg.host, cfg.port, cfg.https, cfg.verify_ssl, cfg.user, cfg.password), now_iso)
    except Exception as exc:
        failed(rt["status"], exc)
        raise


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


def remember_new_macs(req: Any, found: list[dict[str, Any]], now_iso: str) -> None:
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
    """A live sync with the router set up in Settings. Raises why it did not work."""
    brand = router_type(req.settings())
    rt, hist = req.service("home_router"), req.service("history")
    if not is_ready(rt["client"]):
        no = not_set_up(BRANDS[brand])
        raise KeyedError(no["error_key"], no["error"], no["error_params"])
    t0, now_iso = time.monotonic(), _now_iso()
    snap = read_router(rt, brand, now_iso, by_user=True)  # before the lock: a slow router must not hold up the scan and the editor
    with req.service("scan_lock"):
        topo = req.topology()
        was_offline = {str(n["id"]) for n in topo.get("nodes", []) if isinstance(n, dict) and n.get("id") and n.get("online") is False}
        seen_ids: set[str] = set()
        res = rt["apply"](topo, snap, now_iso, seen_ids=seen_ids)
        nodes = [n for n in topo.get("nodes", []) if isinstance(n, dict)]
        for n in nodes:
            nid = str(n.get("id") or "")
            if nid in seen_ids and nid in was_offline:
                hist.add_event("online", nid, n.get("label", nid), f"Online ({BRANDS[brand]} sync)", now_iso, persist=False)
        version = _stamp_and_save(req, topo, now_iso)
        _alert_baseline_drift(req, topo, now_iso)
        if res["newMacs"]:
            remember_new_macs(req, res["newMacs"], now_iso)
        hist.flush()
    duration_ms = int((time.monotonic() - t0) * 1000)
    req.service("log")(f"{BRANDS[brand]} sync v{version} done in {duration_ms}ms: {res['matchedClients']} matched, {len(res['roamed'])} roamed, "
                       f"{len(res['newMacs'])} new MAC(s)")
    return {
        "ok": True,
        "configured": True,
        "routerType": brand,
        "syncedAt": now_iso,
        "durationMs": duration_ms,
        "version": version,
        "online": sum(1 for n in nodes if n.get("online") is True),
        "offline": sum(1 for n in nodes if n.get("online") is False),
        "matchedClients": res["matchedClients"],
        "clientCount": sum(1 for c in snap["clients"].values() if c.get("online")),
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
        "lastProblems": last.get("lastProblems") or [],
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
        req.service("log")(f"Router sync error: {exc}")
        req.send(400, {"ok": False, "configured": is_ready(req.service("home_router")["client"]), **problem(exc)})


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
    brand = clean_router_type(inc["routerType"]) if inc.get("routerType") else router_type(req.settings())
    host = str(inc["host"] or "").strip() if "host" in inc else cur.host
    if not host:
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
    cfg = AsusConfig(
        host=host,
        https=https,
        port=port,
        verify_ssl=bool(inc["verifySsl"]) if "verifySsl" in inc else cur.verify_ssl,
        user=(str(inc["user"] or "").strip() or "admin") if "user" in inc else cur.user,
        password="" if inc.get("clearPassword") is True else test_secret(inc, "password", cur.password, (https, host, port), (cur.https, cur.host, cur.port)),
        timeout_sec=cur.timeout_sec,
        auto_roam=bool(inc["autoRoam"]) if "autoRoam" in inc else cur.auto_roam,
    )
    if brand == "asus":
        req.send(200, asus.test_connection(cfg))
        return
    # The full read, without the map: it signs in, so a wrong password shows here and not at the first sync.
    res = fetch_alt_router_sync(brand, cfg.host, cfg.port, cfg.https, cfg.verify_ssl, cfg.user, cfg.password)
    req.send(200, {"ok": True, "routerType": brand, "model": BRANDS[brand], "clientCount": len(res["clients"]), "apCount": len(res["aps"]), "leasesCount": len(res["leases"])})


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
