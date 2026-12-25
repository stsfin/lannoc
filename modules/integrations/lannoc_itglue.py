"""IT Glue sync (/api/v48/itglue*): devices of the map become configurations there."""
from __future__ import annotations

import threading
import time
from datetime import datetime as _dt, timezone
from pathlib import Path
from typing import Any

from lannoc_common import first_node_ip, number_between, read_json, secret_hint, write_json
from lannoc_helpdesk import _http_json

ITGLUE_REGIONS: dict[str, tuple[str, str]] = {
    "us": ("https://api.itglue.com", "https://app.itglue.com"),
    "eu": ("https://api.eu.itglue.com", "https://app.eu.itglue.com"),
    "au": ("https://api.au.itglue.com", "https://app.au.itglue.com"),
}


def _itglue_links_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v48_itglue_links.json"


def get_itglue_config(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    raw = (saved or {}).get("v48ItGlue")
    cfg = raw if isinstance(raw, dict) else {}
    links = get_itglue_links(data_dir)
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "region": str(cfg.get("region") or "eu"),
        "apiKeyMasked": secret_hint(str(cfg.get("apiKey") or "")),
        "hasKey": bool(cfg.get("apiKey")),
        "organizationId": str(cfg.get("organizationId") or ""),
        "organizationName": str(cfg.get("organizationName") or ""),
        "syncIntervalMin": int(cfg.get("syncIntervalMin") or 60),
        "lastSyncAt": str(cfg.get("lastSyncAt") or ""),
        "lastSyncSummary": str(cfg.get("lastSyncSummary") or ""),
        "linkedCount": len(links),
    }


def save_itglue_config(saved: dict[str, Any], data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v48ItGlue")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    reg = str(body.get("region") or cfg.get("region") or "eu").strip().lower()
    if reg not in ITGLUE_REGIONS:
        reg = "eu"
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", False)))
    cfg["region"] = reg
    new_key = str(body.get("apiKey") or "").strip()
    if new_key and not new_key.startswith("••"):
        cfg["apiKey"] = new_key
    cfg["organizationId"] = str(body.get("organizationId") if "organizationId" in body else cfg.get("organizationId", "")).strip()
    cfg["organizationName"] = str(body.get("organizationName") if "organizationName" in body else cfg.get("organizationName", "")).strip()
    cfg["syncIntervalMin"] = int(number_between("syncIntervalMin", body.get("syncIntervalMin") or cfg.get("syncIntervalMin") or 60, 5, 1440))
    saved["v48ItGlue"] = cfg
    return get_itglue_config(saved, data_dir)


def get_itglue_links(data_dir: Path) -> dict[str, dict[str, Any]]:
    return read_json(_itglue_links_path(data_dir), {}, dict)


def test_itglue_connection(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v48ItGlue") or {}
    from lannoc_secret_refs import resolve_secret
    key = resolve_secret(str(cfg.get("apiKey") or ""))
    if not key:
        raise ValueError("IT Glue API key is required")
    api_base, _ = ITGLUE_REGIONS.get(str(cfg.get("region") or "eu"), ITGLUE_REGIONS["eu"])
    org_id = str(cfg.get("organizationId") or "").strip()
    url = f"{api_base}/organizations/{org_id}" if org_id else f"{api_base}/organizations?page[size]=10"
    hdrs = {"x-api-key": key, "Content-Type": "application/vnd.api+json"}
    status, data = _http_json(url, "GET", hdrs)
    orgs = []
    raw_data = data.get("data") if isinstance(data, dict) else None
    if isinstance(raw_data, list):
        for o in raw_data[:10]:
            orgs.append({"id": str(o.get("id") or ""), "name": str((o.get("attributes") or {}).get("name") or "")})
    elif isinstance(raw_data, dict):
        orgs.append({"id": str(raw_data.get("id") or ""), "name": str((raw_data.get("attributes") or {}).get("name") or "")})
    return {"ok": True, "status": status, "organizations": orgs}


# IT Glue wants a type for every configuration, and each account names its own: the words to look for, best first.
_ITGLUE_TYPE_WORDS = {"router": ("router", "firewall", "network"), "modem": ("modem", "router", "network"), "switch": ("switch", "network"),
                      "unmanaged_switch": ("switch", "network"), "ap": ("wireless", "access point", "network"), "server": ("server",),
                      "nas": ("nas", "storage", "server"), "printer": ("printer",)}
_ITGLUE_SYNC = threading.Lock()


def _itglue_type_id(types: list[tuple[str, str]], category: str) -> str:
    for word in (*_ITGLUE_TYPE_WORDS.get(category, ()), "other", "network"):
        hit = next((tid for tid, name in types if word in name), "")
        if hit:
            return hit
    if not types:
        raise ValueError("IT Glue has no configuration types")
    return types[0][0]


def sync_itglue(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, dry_run: bool = False) -> dict[str, Any]:
    """Sends the devices on the map (name, IP, MAC, serial number) to the organization as configurations. One way: nothing
    is read back. The caller notes the result in the settings (_note_itglue_sync)."""
    cfg = (saved or {}).get("v48ItGlue") or {}
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    api_base, app_base = ITGLUE_REGIONS.get(str(cfg.get("region") or "eu"), ITGLUE_REGIONS["eu"])
    org_id = str(cfg.get("organizationId") or "").strip()
    from lannoc_secret_refs import resolve_secret
    key = resolve_secret(str(cfg.get("apiKey") or ""))
    rows = []
    for n in nodes:
        asset = n.get("asset") if isinstance(n.get("asset"), dict) else {}
        nid = str(n.get("id") or "")
        rows.append({"nodeId": nid, "name": str(n.get("label") or nid or "Device"), "ip": first_node_ip(n), "mac": str(n.get("mac") or ""),
                     "serial": str(asset.get("serial") or n.get("serial") or ""), "vendor": str(n.get("vendor") or ""),
                     "vlan": str(n.get("vlan") or ""), "category": str(n.get("category") or "")})
    links = get_itglue_links(data_dir)
    if dry_run:
        return {"ok": True, "dryRun": True, "deviceCount": len(rows), "syncedCount": 0, "errors": [], "preview": rows[:30], "links": links}
    if not key or not org_id:
        raise ValueError("IT Glue API key and organization ID are required")
    if not _ITGLUE_SYNC.acquire(blocking=False):
        raise ValueError("An IT Glue sync is already running")
    synced, in_a_row = 0, 0
    errors: list[str] = []
    hdrs = {"x-api-key": key, "Content-Type": "application/vnd.api+json"}
    configs = f"{api_base}/organizations/{org_id}/relationships/configurations"
    types: list[tuple[str, str]] | None = None
    try:
        for r in rows:
            attrs = {"name": r["name"], "primary-ip": r["ip"] or None, "mac-address": r["mac"] or None, "serial-number": r["serial"] or None,
                     "notes": f"Synced from Z9 Control Center (Node ID: {r['nodeId']}, VLAN: {r['vlan'] or '-'})"}
            try:
                known = str((links.get(r["nodeId"]) or {}).get("itglueId") or "")
                res: Any = {}
                if known:
                    try:
                        _, res = _http_json(f"{configs}/{known}", "PATCH", hdrs, {"data": {"type": "configurations", "attributes": attrs}})
                    except RuntimeError as exc:
                        if not str(exc).startswith("HTTP 404"):
                            raise
                        known = ""  # deleted in IT Glue: create it again
                if not known:
                    if types is None:
                        _, listed = _http_json(f"{api_base}/configuration_types?page[size]=500", "GET", hdrs)
                        types = [(str(t.get("id")), str((t.get("attributes") or {}).get("name") or "").lower()) for t in (listed.get("data") or [])]
                    attrs["configuration-type-id"] = _itglue_type_id(types, r["category"])
                    _, res = _http_json(configs, "POST", hdrs, {"data": {"type": "configurations", "attributes": attrs}})
                cid = str((res.get("data") or {}).get("id") or known)
                if not cid:
                    raise RuntimeError("IT Glue answered without an ID")
                links[r["nodeId"]] = {"itglueId": cid, "name": r["name"], "url": f"{app_base}/{org_id}/configurations/{cid}",
                                      "syncedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
                synced += 1
                in_a_row = 0
            except Exception as exc:
                errors.append(f"{r['name']}: {exc}")
                in_a_row += 1
                if in_a_row >= 3:  # a wrong key or no network: the rest would fail the same way
                    break
        write_json(_itglue_links_path(data_dir), links)
    finally:
        _ITGLUE_SYNC.release()
    return {"ok": not errors, "dryRun": False, "deviceCount": len(rows), "syncedCount": synced, "errors": errors[:15], "preview": rows[:30], "links": links}


def _note_itglue_sync(saved: dict[str, Any], res: dict[str, Any]) -> None:
    cfg = saved.get("v48ItGlue")
    if isinstance(cfg, dict):
        cfg["lastSyncAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        cfg["lastSyncSummary"] = f"{res.get('syncedCount', 0)}/{res.get('deviceCount', 0)}" + (f" · {res['errors'][0]}" if res.get("errors") else "")


def itglue_sync_due(saved: dict[str, Any], now: float | None = None) -> bool:
    """Whether the card's interval has passed since the last sync, failed ones included."""
    cfg = (saved or {}).get("v48ItGlue")
    if not isinstance(cfg, dict) or not (cfg.get("enabled") and cfg.get("apiKey") and cfg.get("organizationId")):
        return False
    try:
        last = _dt.strptime(str(cfg.get("lastSyncAt") or ""), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return True
    return (now or time.time()) - last >= max(5, int(cfg.get("syncIntervalMin") or 60)) * 60


def run_due_itglue_sync(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, update_settings: Any, log: Any = print) -> bool:
    """Starts the scheduled sync in the background when it is due."""
    if not itglue_sync_due(saved) or _ITGLUE_SYNC.locked():
        return False

    def run() -> None:
        try:
            res = sync_itglue(saved, topology, data_dir)
        except Exception as exc:
            res = {"syncedCount": 0, "deviceCount": len((topology or {}).get("nodes") or []), "errors": [str(exc)]}
        update_settings(lambda cur: _note_itglue_sync(cur, res))
        log(f"IT Glue sync: {res['syncedCount']}/{res['deviceCount']} devices" + (f", {res['errors'][0]}" if res["errors"] else ""))

    threading.Thread(target=run, daemon=True, name="itglue-sync").start()
    return True


def route_v48_itglue_get(req: Any) -> None:
    req.send(200, get_itglue_config(req.settings(), req.data_dir))


def route_v48_itglue_links(req: Any) -> None:
    req.send(200, {"ok": True, "links": get_itglue_links(req.data_dir)})


def route_v48_itglue_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_itglue_config(cur, req.data_dir, body)))


def route_v48_itglue_test(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, test_itglue_connection(req.settings()))


def route_v48_itglue_sync(req: Any) -> None:
    body = req.body(allow_empty=True)
    cur = req.settings()
    dry = bool(body.get("dryRun", False))
    res = sync_itglue(cur, req.topology(), req.data_dir, dry_run=dry)
    if not dry:
        req.update_settings(lambda latest: _note_itglue_sync(latest, res))
    req.send(200, res)


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v48/itglue/config", route_v48_itglue_get, "psa_billing"),
    ("GET", "/api/v48/itglue/links", route_v48_itglue_links, "psa_billing"),
    ("POST", "/api/v48/itglue/config", route_v48_itglue_save, "psa_billing"),
    ("POST", "/api/v48/itglue/test", route_v48_itglue_test, "psa_billing"),
    ("POST", "/api/v48/itglue/sync", route_v48_itglue_sync, "psa_billing"),
]
