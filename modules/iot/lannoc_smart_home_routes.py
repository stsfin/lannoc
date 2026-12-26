"""Z9 Control Center: smart-home hub API routes (/api/dirigera, /api/hue, /api/homey, /api/ha).

IKEA DIRIGERA and Philips Hue (status, pairing, test, sync to the map, removing the synced map nodes), Homey (test,
sync, remove) and Home Assistant (status, test, climate sync, publishing the map's sensors, Matter mDNS discovery,
remove). The hub clients live in dirigera_client.py, hue_client.py, homey_client.py and ha_client.py.

The four clients and their last-known status stay in serve_map, because Settings and the scan loop's auto-sync use them
too: the "smart_home" service hands them over (see _smart_home_runtime there). Sign-in and the admin check of these POST
routes run in serve_map before the router.
"""
from __future__ import annotations

import datetime
import time
from typing import Any

from dirigera_client import apply_dirigera_snapshot, remove_dirigera_map_nodes, validate_dirigera_host
from ha_client import HaConfig, HomeAssistantClient, apply_ha_snapshot, discover_matter_mdns, remove_ha_map_nodes, validate_ha_host
from homey_client import apply_homey_snapshot, remove_homey_map_nodes
from hue_client import apply_hue_snapshot, remove_hue_map_nodes, validate_hue_host
from hue_client import discover_bridges as discover_hue_bridges
from lannoc_baseline import alert_on_drift
from lannoc_hub_map import setup_error
import lannoc_alert_followup
from lannoc_router import error_answer
from lannoc_ssdp_discovery import discover_ssdp_services


def _now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _port(val: Any, default_port: int) -> int:
    try:
        p = int(val)
        return p if 1 <= p <= 65535 else default_port
    except (TypeError, ValueError):
        return default_port


def _json_object(req: Any) -> dict[str, Any] | None:
    """The JSON body (may be empty), or None after answering 400 when it is not an object."""
    body = req.http._read_json_body(allow_empty=True)
    if not isinstance(body, dict):
        req.send(400, {"ok": False, "error": "Invalid JSON body"})
        return None
    return body


def _bump_and_save(req: Any, topo: dict[str, Any]) -> dict[str, Any]:
    meta = topo.setdefault("meta", {})
    meta["version"] = int(meta.get("version") or 1) + 1
    req.service("save_topology")(topo)
    return meta


def _sync_history(rt: dict[str, Any], topo: dict[str, Any], res: dict[str, Any], source: str, now_iso: str) -> None:
    hist = rt["history"]
    critical = {n.get("id") for n in topo.get("nodes") or [] if isinstance(n, dict) and n.get("critical") is True and not n.get("mobileDevice")}
    mobile_ids = {n.get("id") for n in topo.get("nodes") or [] if isinstance(n, dict) and n.get("mobileDevice")}
    for ev in res.get("cameOnline") or []:
        hist.add_event("online", ev["id"], ev["label"], f"Reachable ({source})", now_iso, persist=False)
    for ev in res.get("wentOffline") or []:
        if ev["id"] in mobile_ids:
            continue
        hist.add_event("offline", ev["id"], ev["label"], f"Unreachable ({source})", now_iso, persist=False)
        if ev["id"] in critical:  # the next scan no longer sees it as a change
            rt["notify_alert"]("critical_offline", ev["id"], ev["label"], f"Critical device {ev['label']} went offline", now_iso)
            rt["page_alert"]("critical_offline", ev["label"])
    if res.get("cameOnline") or res.get("wentOffline"):
        hist.flush()


def _check_baseline(req: Any, topo: dict[str, Any], now_iso: str) -> None:
    rt = req.service("smart_home")
    if not (rt["alert_settings"]().get("onBaselineDrift") or lannoc_alert_followup.anyone_wants(req.data_dir, req.settings(), "drift")):
        return
    alert_on_drift(req.topology_path(), topo, rt["notify_alert"], now_iso)


def _stay_off(rt: dict[str, Any], kind: str, client: Any) -> bool:
    """After "remove from the map": without this the next status scan put every device back. True when a switch changed."""
    setting, on = ("autoSyncOnScan", "auto_on_scan") if kind == "homeAssistant" else ("syncToMap", "sync_to_map")
    if not getattr(client.cfg, on, False):
        return False

    def _mut(saved: dict[str, Any]) -> None:
        saved[kind] = {**(saved[kind] if isinstance(saved.get(kind), dict) else {}), setting: False}

    rt["save_settings"](_mut)
    return True


def _clear_nodes(req: Any, remove_fn: Any, name: str, kind: str) -> None:
    rt = req.service("smart_home")
    try:
        with req.service("scan_lock"):
            topo = req.topology()
            removed = remove_fn(topo)
            meta = topo.setdefault("meta", {})
            if removed > 0:
                meta["version"] = int(meta.get("version") or 1) + 1
                req.service("save_topology")(topo)
        rt["log"](f"Removed {removed} synced {name} map node(s)")
        sync_off = _stay_off(rt, kind, rt["ha" if kind == "homeAssistant" else kind])
        req.send(200, {"ok": True, "removedCount": removed, "syncOff": sync_off, "version": int(meta.get("version") or 1), "topology": topo})
    except Exception as exc:
        rt["log"](f"{name} clear-nodes error: {exc}")
        req.send(500, error_answer(exc, req.path))


# --- IKEA DIRIGERA and Philips Hue ------------------------------------------------------------------------------
# The two hubs work alike: kind is "dirigera" or "hue".

_HUB = {
    "dirigera": {"name": "DIRIGERA", "hub": "DIRIGERA Hub", "model": "DIRIGERA Hub for smart products", "secret": "token",
                 "secret_cfg": "token", "has": "hasToken", "apply": apply_dirigera_snapshot, "validate": validate_dirigera_host,
                 "remove": remove_dirigera_map_nodes,
                 "log_name": "DIRIGERA", "history": "DIRIGERA"},
    "hue": {"name": "Philips Hue", "hub": "Philips Hue Bridge", "model": "Hue Bridge", "secret": "appKey",
            "secret_cfg": "app_key", "has": "hasAppKey", "apply": apply_hue_snapshot, "validate": validate_hue_host,
            "remove": remove_hue_map_nodes,
            "log_name": "Philips Hue", "history": "Philips Hue"},
}


def _hub_status(req: Any, kind: str) -> dict[str, Any]:
    rt = req.service("smart_home")
    client, last, h = rt[kind], rt[kind + "_status"], _HUB[kind]
    cfg = client.cfg
    return {
        "ok": True,
        "enabled": bool(cfg.enabled),
        "configured": bool(client.is_configured),
        "host": cfg.host,
        "port": int(cfg.port),
        h["has"]: bool(getattr(cfg, h["secret_cfg"])),
        "syncToMap": bool(cfg.sync_to_map),
        "autoSyncOnScan": bool(cfg.auto_sync_on_scan),
        "connected": bool(last.get("connected")),
        "lastSyncAt": last.get("lastSyncAt"),
        "lastError": last.get("lastError"),
        "hubName": last.get("hubName") or "",
        "firmwareVersion": last.get("firmwareVersion") or "",
        "totalDevices": int(last.get("totalDevices") or 0),
        "reachableDevices": int(last.get("reachableDevices") or 0),
    }


def run_hub_sync(req: Any, kind: str, sync_to_map: bool | None = None) -> dict[str, Any]:
    """A standalone live sync against the configured DIRIGERA hub or Hue Bridge."""
    rt = req.service("smart_home")
    client, last, h = rt[kind], rt[kind + "_status"], _HUB[kind]
    if not client.is_configured:
        return {**setup_error(h["name"]).refusal(), "configured": False}
    use_sync_to_map = bool(client.cfg.sync_to_map) if sync_to_map is None else bool(sync_to_map)
    now_iso = _now_iso()
    t0 = time.monotonic()
    try:
        snap = client.fetch_snapshot()  # before the lock: a hub that is switched off would hold up every scan
    except Exception as exc:
        last.update({"connected": False, "lastError": str(exc)})
        raise
    with req.service("scan_lock"):
        topo = req.topology()
        res = h["apply"](topo, snap, now_iso, host=client.cfg.host, sync_to_map=use_sync_to_map)
        _sync_history(rt, topo, res, h["history"], now_iso)
        meta = _bump_and_save(req, topo)
        _check_baseline(req, topo, now_iso)
        rt["record_" + kind](snap, now_iso)
    if kind == "dirigera":
        from lannoc_smart_plug_meters import record_hub_plug_meters
        record_hub_plug_meters(req.data_dir, "dirigera", snap.get("devices") or [])
    duration_ms = int((time.monotonic() - t0) * 1000)
    rt["log"](f"{h['log_name']} sync v{meta['version']} done in {duration_ms}ms: "
              f"{res['reachableDevices']}/{res['totalDevices']} reachable "
              f"(+{res['addedCount']} added, {res['updatedCount']} updated)")
    return {
        "ok": True,
        "configured": True,
        "durationMs": duration_ms,
        "version": meta["version"],
        "hub": snap.get("hub"),
        "totalDevices": res["totalDevices"],
        "reachableDevices": res["reachableDevices"],
        "lowBatteryCount": res["lowBatteryCount"],
        "addedCount": res["addedCount"],
        "updatedCount": res["updatedCount"],
        "topology": topo,
    }


def _save_pairing(req: Any, kind: str, pair_res: dict[str, Any]) -> None:
    """Stores the paired host, port and secret in Settings and applies them to the running client."""
    rt = req.service("smart_home")
    cur, h = rt[kind].cfg, _HUB[kind]

    def _mut(saved: dict[str, Any]) -> None:
        sa = dict(saved.get(kind) or {}) if isinstance(saved.get(kind), dict) else {}
        sa["host"] = pair_res["host"]
        sa["port"] = pair_res["port"]
        sa[h["secret"]] = pair_res[h["secret"]]
        sa["enabled"] = True
        if "syncToMap" not in sa:
            sa["syncToMap"] = bool(cur.sync_to_map)
        if "autoSyncOnScan" not in sa:
            sa["autoSyncOnScan"] = bool(cur.auto_sync_on_scan)
        saved[kind] = sa

    rt["save_settings"](_mut)


def _paired(req: Any, kind: str, pair_res: dict[str, Any]) -> None:
    """After pairing: save, read the hub once, answer."""
    rt = req.service("smart_home")
    client, h = rt[kind], _HUB[kind]
    _save_pairing(req, kind, pair_res)
    hub_name, total_devices, reachable_devices = h["hub"], 0, 0
    now_iso = _now_iso()
    try:
        snap = client.fetch_snapshot()
        rt["record_" + kind](snap, now_iso)
        hub = snap.get("hub") if isinstance(snap.get("hub"), dict) else {}
        hub_name = str(hub.get("name") or hub_name)
        total_devices = int(snap.get("totalDevices") or 0)
        reachable_devices = int(snap.get("reachableDevices") or 0)
    except Exception as exc:
        rt[kind + "_status"].update({"connected": False, "lastError": str(exc)})
    rt["log"](f"Completed {h['log_name']} pairing with {pair_res['host']}:{pair_res['port']} ({total_devices} devices)")
    req.send(200, {"ok": True, "configured": True, h["has"]: True, "host": pair_res["host"], "port": pair_res["port"],
                   "hubName": hub_name, "totalDevices": total_devices, "reachableDevices": reachable_devices})


def _hub_test(req: Any, kind: str) -> None:
    body = _json_object(req)
    if body is None:
        return
    rt = req.service("smart_home")
    client, h = rt[kind], _HUB[kind]
    inc = body.get(kind) if isinstance(body.get(kind), dict) else body
    host = inc.get("host") if ("host" in inc and inc.get("host") not in (None, "")) else client.cfg.host
    port = inc.get("port") if ("port" in inc and inc.get("port") not in (None, "")) else client.cfg.port
    raw = inc.get(h["secret"])
    secret = str(raw).strip() if raw is not None and str(raw).strip() != "" else getattr(client.cfg, h["secret_cfg"])
    override = {"token_override": secret} if kind == "dirigera" else {"app_key_override": secret}
    snap = client.fetch_snapshot(host_override=host, port_override=port, **override)
    hub = snap.get("hub") if isinstance(snap.get("hub"), dict) else {}
    if h["validate"](host) == client.cfg.host and int(port) == int(client.cfg.port):
        rt["record_" + kind](snap, _now_iso())
    req.send(200, {
        "ok": True,
        "hubName": hub.get("name") or h["hub"],
        "model": hub.get("model") or h["model"],
        "firmwareVersion": hub.get("firmwareVersion") or "",
        "totalDevices": int(snap.get("totalDevices") or 0),
        "reachableDevices": int(snap.get("reachableDevices") or 0),
        "lowBatteryCount": int(snap.get("lowBatteryCount") or 0),
    })


def _hub_sync(req: Any, kind: str) -> None:
    body = _json_object(req)
    if body is None:
        return
    sync_override: bool | None = None
    if "syncToMap" in body and body["syncToMap"] is not None:
        sync_override = bool(body["syncToMap"])
    try:
        res = run_hub_sync(req, kind, sync_to_map=sync_override)
    except ValueError:
        raise
    except Exception as exc:
        req.service("smart_home")["log"](f"{_HUB[kind]['log_name']} sync error: {exc}")
        raise
    req.send_result(res)


def _route_dirigera_status(req: Any) -> None:
    req.send(200, _hub_status(req, "dirigera"))


def _route_dirigera_pair_start(req: Any) -> None:
    body = _json_object(req)
    if body is None:
        return
    rt = req.service("smart_home")
    client = rt["dirigera"]
    host = body.get("host") if "host" in body and body.get("host") is not None else client.cfg.host
    port = body.get("port") if "port" in body and body.get("port") is not None else client.cfg.port
    res = client.start_pairing(host, port)
    rt["log"](f"Started DIRIGERA pairing with {res['host']}:{res['port']}")
    req.send(200, res)


def _route_dirigera_pair_complete(req: Any) -> None:
    body = _json_object(req)
    if body is None:
        return
    client_name = str(body.get("name") or "").strip() or "Z9 Control Center"
    _paired(req, "dirigera", req.service("smart_home")["dirigera"].complete_pairing(client_name=client_name))


def _route_dirigera_test(req: Any) -> None:
    _hub_test(req, "dirigera")


def _route_dirigera_sync(req: Any) -> None:
    _hub_sync(req, "dirigera")


def _route_dirigera_clear_nodes(req: Any) -> None:
    _clear_nodes(req, remove_dirigera_map_nodes, "DIRIGERA", "dirigera")


def _route_hue_status(req: Any) -> None:
    req.send(200, _hub_status(req, "hue"))


def _route_hue_discover(req: Any) -> None:
    try:
        bridges = discover_hue_bridges(timeout_sec=5.0)
        if not bridges:
            # Fallback to local SSDP scan for Philips Hue
            try:
                for item in discover_ssdp_services(timeout_sec=2.0):
                    blob = f"{item.get('server', '')} {item.get('st', '')} {item.get('usn', '')}".lower()
                    if "hue" in blob or "ipbridge" in blob:
                        ip = str(item.get("ip") or "").strip()
                        if ip:
                            bridges.append({"id": "", "host": ip, "port": 443})
            except Exception:
                pass
        req.send(200, {"ok": True, "bridges": bridges})
    except Exception as exc:
        req.send(500, error_answer(exc, req.path))


def _route_hue_pair(req: Any) -> None:
    body = _json_object(req)
    if body is None:
        return
    client = req.service("smart_home")["hue"]
    host = body.get("host") if "host" in body and body.get("host") is not None else client.cfg.host
    port = body.get("port") if "port" in body and body.get("port") is not None else client.cfg.port
    app_name = str(body.get("appName") or "").strip() or "z9#server"
    _paired(req, "hue", client.pair(host, port, app_name=app_name))


def _route_hue_test(req: Any) -> None:
    _hub_test(req, "hue")


def _route_hue_sync(req: Any) -> None:
    _hub_sync(req, "hue")


def _route_hue_clear_nodes(req: Any) -> None:
    _clear_nodes(req, remove_hue_map_nodes, "Philips Hue", "hue")


# --- Homey ----------------------------------------------------------------------------------------------------

def _route_homey_test(req: Any) -> None:
    body = req.body(allow_empty=True) or {}
    inc = body.get("homey") if isinstance(body.get("homey"), dict) else body
    req.send(200, req.service("smart_home")["homey"].fetch_snapshot(
        host_override=str(inc.get("host") or ""),
        port_override=inc.get("port"),
        https_override=inc["https"] if "https" in inc else None,
        verify_ssl_override=inc["verifySsl"] if "verifySsl" in inc else None,
        token_override=str(inc.get("token") or ""),
    ))


def _route_homey_sync(req: Any) -> None:
    rt = req.service("smart_home")
    homey, last = rt["homey"], rt["homey_status"]
    try:
        if not homey.is_configured:
            req.send(400, setup_error("Homey").refusal())
            return
        now_iso = _now_iso()
        t0 = time.monotonic()
        snap = homey.fetch_snapshot()
        with req.service("scan_lock"):
            topo = req.topology()
            res = apply_homey_snapshot(topo, snap, now_iso, host=homey.cfg.host, sync_to_map=homey.cfg.sync_to_map)
            _sync_history(rt, topo, res, "Homey", now_iso)
            meta = _bump_and_save(req, topo)
            last.update({"configured": True, "connected": True, "lastSyncAt": now_iso, "lastError": None, "deviceCount": int(snap.get("deviceCount") or 0)})
            _check_baseline(req, topo, now_iso)
        from lannoc_smart_plug_meters import record_hub_plug_meters
        record_hub_plug_meters(req.data_dir, "homey", snap.get("devices") or [])
        req.send(200, {"ok": True, "durationMs": int((time.monotonic() - t0) * 1000), "version": meta["version"], "snapshot": snap, **res, "topology": topo})
    except Exception as exc:
        last.update({"connected": False, "lastError": str(exc)})
        req.send(400, error_answer(exc, req.path))


def _route_homey_clear_nodes(req: Any) -> None:
    _clear_nodes(req, remove_homey_map_nodes, "Homey", "homey")


# --- Home Assistant -------------------------------------------------------------------------------------------

def _route_ha_status(req: Any) -> None:
    req.send(200, {"ok": True, "homeAssistant": req.service("smart_home")["ha_settings"]()})


def _route_ha_test(req: Any) -> None:
    rt = req.service("smart_home")
    last = rt["ha_status"]
    saved_one = True  # only a test of the saved address says something about its status
    try:
        body = req.http._read_json_body(allow_empty=True)
        cfg = rt["ha"].cfg
        if isinstance(body, dict) and body:
            saved_one = False
            host_v = validate_ha_host(str(body.get("host") or cfg.host))
            port_v = _port(body.get("port"), cfg.port or 8123)
            https_v = bool(body["https"]) if "https" in body and body["https"] is not None else cfg.https
            tok_v = str(body.get("token") or "").strip() or cfg.token
            saved_one = (host_v, port_v, https_v) == (cfg.host, cfg.port, cfg.https)
            client = HomeAssistantClient(HaConfig(enabled=True, host=host_v, port=port_v, https=https_v, verify_ssl=cfg.verify_ssl, token=tok_v))
        else:
            client = rt["ha"]
        res = client.test_connection()
        if saved_one:
            last.update({
                "connected": True,
                "lastError": None,
                "locationName": res.get("locationName", ""),
                "version": res.get("version", ""),
                "climateCount": int(res.get("climateCount") or 0),
            })
        req.send(200, res)
    except Exception as exc:
        if saved_one:
            last.update({"connected": False, "lastError": str(exc)})
        req.send(400, error_answer(exc, req.path))


def _route_ha_sync(req: Any) -> None:
    rt = req.service("smart_home")
    last = rt["ha_status"]
    try:
        climates = rt["ha"].fetch_climate_devices()
        now_iso = _now_iso()
        with req.service("scan_lock"):
            topo = req.topology()
            summary = apply_ha_snapshot(topo, climates, rt["ha"].cfg.host)
            _sync_history(rt, topo, summary, "Home Assistant", now_iso)
            meta = _bump_and_save(req, topo)
            _check_baseline(req, topo, now_iso)
        last.update({"connected": True, "lastSyncAt": now_iso, "lastError": None, "climateCount": len(climates)})
        req.send(200, {"ok": True, "version": int(meta["version"]), "climates": climates, "summary": summary,
                       "topology": topo, "homeAssistant": rt["ha_settings"]()})
    except Exception as exc:
        last["connected"] = False
        last["lastError"] = str(exc)
        req.send(400, error_answer(exc, req.path))


def _route_ha_publish_sensors(req: Any) -> None:
    req.send(200, req.service("smart_home")["ha"].publish_lanmap_sensors(req.topology()))


def _route_ha_clear_nodes(req: Any) -> None:
    _clear_nodes(req, remove_ha_map_nodes, "Home Assistant", "homeAssistant")


def _route_ha_mdns(req: Any) -> None:
    try:
        req.send(200, {"ok": True, "devices": discover_matter_mdns(1.5)})
    except Exception as exc:
        req.send(500, error_answer(exc, req.path))


# --- the status scan --------------------------------------------------------------------------------------------

def sync_on_scan(rt: dict[str, Any], topo: dict[str, Any], now_iso: str) -> dict[str, dict[str, Any]]:
    """Reads every hub whose card asks for it during a status scan, and writes into the scan's map. The scan itself notes in
    the history what changed. A hub that does not answer costs its timeout and nothing else."""
    out: dict[str, dict[str, Any]] = {}
    for kind in ("dirigera", "hue", "homey", "homeAssistant"):
        client = rt["ha" if kind == "homeAssistant" else kind]
        last = rt["ha_status" if kind == "homeAssistant" else kind + "_status"]
        cfg = client.cfg
        info = out[kind] = {"configured": bool(client.is_configured), "synced": False, "error": None}
        auto = cfg.auto_on_scan if kind == "homeAssistant" else cfg.auto_sync_on_scan
        if not (cfg.enabled and client.is_configured and auto):
            continue
        try:
            if kind == "homeAssistant":
                climates = client.fetch_climate_devices()
                res = apply_ha_snapshot(topo, climates, cfg.host)
                last.update({"connected": True, "lastSyncAt": now_iso, "lastError": None, "climateCount": len(climates)})
                info.update({"addedCount": res["added"], "updatedCount": res["updated"], "totalDevices": res["total"]})
            elif kind == "homey":
                snap = client.fetch_snapshot()
                res = apply_homey_snapshot(topo, snap, now_iso, host=cfg.host, sync_to_map=bool(cfg.sync_to_map))
                last.update({"connected": True, "lastSyncAt": now_iso, "lastError": None, "deviceCount": int(snap.get("deviceCount") or 0)})
                info.update({"addedCount": res["added"], "updatedCount": res["updated"], "totalDevices": res["deviceCount"]})
                if rt.get("data_dir"):
                    from lannoc_smart_plug_meters import record_hub_plug_meters
                    record_hub_plug_meters(rt["data_dir"], "homey", snap.get("devices") or [])
            else:
                snap = client.fetch_snapshot()
                res = _HUB[kind]["apply"](topo, snap, now_iso, host=cfg.host, sync_to_map=bool(cfg.sync_to_map))
                rt["record_" + kind](snap, now_iso)
                info.update({k: res[k] for k in ("totalDevices", "reachableDevices", "lowBatteryCount", "addedCount", "updatedCount")})
                if kind == "dirigera" and rt.get("data_dir"):
                    from lannoc_smart_plug_meters import record_hub_plug_meters
                    record_hub_plug_meters(rt["data_dir"], "dirigera", snap.get("devices") or [])
            info["synced"] = True
        except Exception as exc:
            info["error"] = str(exc)
            last.update({"connected": False, "lastError": str(exc)})
            rt["log"](f"{kind} skipped in the status scan: {exc}")
    return out


ROUTES = [
    ("GET", "/api/dirigera/status", _route_dirigera_status, "iot"),
    ("POST", "/api/dirigera/pair/start", _route_dirigera_pair_start, "iot"),
    ("POST", "/api/dirigera/pair/complete", _route_dirigera_pair_complete, "iot"),
    ("POST", "/api/dirigera/test", _route_dirigera_test, "iot"),
    ("POST", "/api/dirigera/sync", _route_dirigera_sync, "iot"),
    ("POST", "/api/dirigera/clear-nodes", _route_dirigera_clear_nodes, "iot"),
    ("GET", "/api/hue/status", _route_hue_status, "iot"),
    ("POST", "/api/hue/discover", _route_hue_discover, "iot"),
    ("POST", "/api/hue/pair", _route_hue_pair, "iot"),
    ("POST", "/api/hue/test", _route_hue_test, "iot"),
    ("POST", "/api/hue/sync", _route_hue_sync, "iot"),
    ("POST", "/api/hue/clear-nodes", _route_hue_clear_nodes, "iot"),
    ("POST", "/api/homey/test", _route_homey_test, "iot"),
    ("POST", "/api/homey/sync", _route_homey_sync, "iot"),
    ("POST", "/api/homey/clear-nodes", _route_homey_clear_nodes, "iot"),
    ("GET", "/api/ha/status", _route_ha_status, "iot"),
    ("POST", "/api/ha/test", _route_ha_test, "iot"),
    ("POST", "/api/ha/sync", _route_ha_sync, "iot"),
    ("POST", "/api/ha/clear-nodes", _route_ha_clear_nodes, "iot"),
    ("POST", "/api/ha/mdns-discover", _route_ha_mdns, "iot"),
    ("POST", "/api/ha/publish-sensors", _route_ha_publish_sensors, "iot"),
]
