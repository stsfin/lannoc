"""NetBox and Snipe-IT (/api/v49/cmdb/*): compares the map with the inventory there."""
from __future__ import annotations

import html
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_cmdb_push import (
    get_device_baseline,
    match_remote_record,
    node_desired_fields,
    plan_field_updates,
    save_device_baseline,
    select_topology_nodes,
    sent_summary,
    why,
)
from lannoc_common import KeyedError, append_audit, node_ips, secret_hint
from lannoc_rmm_endpoint_tools import confirmed_actor


def _resolve_secret_cfg(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    from lannoc_secret_refs import resolve_secret
    return resolve_secret(s)


def _clean_category_mappings(raw: Any) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    if not isinstance(raw, dict):
        return out
    for cat, vals in raw.items():
        ck = str(cat or "").strip().lower()[:40]
        if not ck or not isinstance(vals, dict):
            continue
        entry: dict[str, int] = {}
        for fld in ("device_type", "role", "model_id", "status_id"):
            if fld in vals and vals[fld] not in (None, ""):
                try:
                    iv = int(vals[fld])
                    if iv > 0:
                        entry[fld] = iv
                except (TypeError, ValueError):
                    continue
        if entry:
            out[ck] = entry
    return out


def get_cmdb_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v49Cmdb")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "provider": str(cfg.get("provider") or "netbox"),
        "baseUrl": str(cfg.get("baseUrl") or ""),
        "apiTokenMasked": secret_hint(str(cfg.get("apiToken") or "")),
        "hasToken": bool(cfg.get("apiToken")),
        "siteSlug": str(cfg.get("siteSlug") or "default"),
        "categoryMappings": _clean_category_mappings(cfg.get("categoryMappings")),
        "lastSyncAt": str(cfg.get("lastSyncAt") or ""),
        "lastSyncSummary": str(cfg.get("lastSyncSummary") or ""),
    }


def save_cmdb_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49Cmdb")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    prov = str(body.get("provider") or cfg.get("provider") or "netbox").strip().lower()
    if prov not in ("netbox", "snipeit"):
        prov = "netbox"
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", False)))
    cfg["provider"] = prov
    cfg["baseUrl"] = str(body.get("baseUrl") if "baseUrl" in body else cfg.get("baseUrl", "")).strip().rstrip("/")
    new_tok = str(body.get("apiToken") or "").strip()
    if new_tok and not new_tok.startswith("••"):
        cfg["apiToken"] = new_tok
    cfg["siteSlug"] = str(body.get("siteSlug") if "siteSlug" in body else cfg.get("siteSlug", "default")).strip() or "default"
    if "categoryMappings" in body:
        cfg["categoryMappings"] = _clean_category_mappings(body.get("categoryMappings"))
    saved["v49Cmdb"] = cfg
    return get_cmdb_config(saved)


def _cmdb_req(url: str, prov: str, token: str, method: str = "GET", payload: dict[str, Any] | None = None) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Token {token}" if prov == "netbox" else f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=10) as resp:
        txt = resp.read().decode("utf-8", errors="replace")
        return resp.status, (json.loads(txt) if txt else {})


def test_cmdb_connection(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v49Cmdb") or {}
    base = str(cfg.get("baseUrl") or "").rstrip("/")
    prov = str(cfg.get("provider") or "netbox")
    tok = _resolve_secret_cfg(str(cfg.get("apiToken") or ""))
    if not base or not tok:
        raise ValueError("CMDB Base URL and API Token are required")
    url = f"{base}/api/status/" if prov == "netbox" else f"{base}/api/v1/hardware?limit=1"
    status, data = _cmdb_req(url, prov, tok, "GET")
    ver = str(data.get("netbox-version") or f"total={data.get('total', '?')}") if isinstance(data, dict) else "ok"
    return {"ok": True, "provider": prov, "status": status, "version": ver}


def _cmdb_devices(prov: str, base: str, tok: str, site: str) -> list[dict[str, str]]:
    """ID, name, address, serial number, and notes/comments of every device in NetBox or asset in Snipe-IT."""
    out: list[dict[str, str]] = []
    while len(out) < 10_000:
        if prov == "netbox":
            where = f"&site={urllib.parse.quote(site)}" if site and site != "default" else ""
            _, res = _cmdb_req(f"{base}/api/dcim/devices/?limit=250&offset={len(out)}{where}", prov, tok)
            rows = [{
                "id": str(r.get("id") or ""),
                "name": str(r.get("name") or ""),
                "ip": str((r.get("primary_ip") or {}).get("address") or "").split("/")[0],
                "serial": str(r.get("serial") or ""),
                "notes": str(r.get("comments") or ""),
            } for r in res.get("results") or [] if isinstance(r, dict)]
            total = int(res.get("count") or 0)
        else:
            _, res = _cmdb_req(f"{base}/api/v1/hardware?limit=250&offset={len(out)}", prov, tok)
            if str(res.get("status") or "") == "error":  # Snipe-IT reports a refusal with status 200
                raise ValueError(f"Snipe-IT: {res.get('messages') or 'error'}")
            rows = [{
                "id": str(r.get("id") or ""),
                "name": html.unescape(str(r.get("name") or "")),  # Snipe-IT writes & as &amp; in its answers
                "ip": "",
                "serial": html.unescape(str(r.get("serial") or "")),
                "notes": html.unescape(str(r.get("notes") or "")),
            } for r in res.get("rows") or [] if isinstance(r, dict)]
            total = int(res.get("total") or 0)
        out.extend(rows)
        if not rows or len(out) >= total:
            break
    return out


def compare_cmdb(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    """Which devices on the map NetBox or Snipe-IT knows, by name, address or serial number. Nothing is written there or here."""
    cfg = (saved or {}).get("v49Cmdb") or {}
    prov = str(cfg.get("provider") or "netbox")
    base = str(cfg.get("baseUrl") or "").rstrip("/")
    tok = _resolve_secret_cfg(str(cfg.get("apiToken") or ""))
    if not base or not tok:
        raise ValueError("CMDB Base URL and API Token are required")
    remote = _cmdb_devices(prov, base, tok, str(cfg.get("siteSlug") or ""))

    def marks(name: str, ips: list[str], serial: str) -> set[tuple[str, str]]:
        n = name.strip().lower()
        return {("name", x) for x in (n, n.split(".")[0]) if x} | {("ip", i) for i in ips if i} | ({("serial", serial.strip().lower())} if serial.strip() else set())

    there = [(r, marks(r["name"], [r["ip"]], r["serial"])) for r in remote]
    known = set().union(*(m for _, m in there)) if there else set()
    here_all: set[tuple[str, str]] = set()
    only_map: list[str] = []
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    for n in nodes:
        asset = n.get("asset") if isinstance(n.get("asset"), dict) else {}
        label = str(n.get("label") or n.get("id") or "")
        m = marks(label, node_ips(n), str(asset.get("serial") or ""))
        here_all |= m
        if not m & known:
            only_map.append(label)
    only_there = [r["name"] or r["serial"] or r["ip"] for r, m in there if not m & here_all]
    both = len(nodes) - len(only_map)
    return {"ok": True, "provider": prov, "mapCount": len(nodes), "remoteCount": len(remote), "matchCount": both,
            "onlyOnMap": only_map[:200], "onlyOnMapCount": len(only_map), "onlyThere": only_there[:200], "onlyThereCount": len(only_there),
            "summary": f"{prov}: {both} in both · {len(only_map)} only on the map · {len(only_there)} only in {prov}"}


def _cmdb_creds(saved: dict[str, Any]) -> tuple[str, str, str, str]:
    cfg = (saved or {}).get("v49Cmdb") or {}
    prov = str(cfg.get("provider") or "netbox").strip().lower()
    base = str(cfg.get("baseUrl") or "").rstrip("/")
    tok = _resolve_secret_cfg(str(cfg.get("apiToken") or ""))
    site = str(cfg.get("siteSlug") or "default").strip() or "default"
    if not base or not tok:
        raise ValueError("CMDB Base URL and API Token are required")
    return prov, base, tok, site


def _pick(base: str, prov: str, tok: str, path: str, what: str) -> dict[str, Any]:
    """The first entry of a list there. Without one a new device cannot be created: guessing an ID could put it in a wrong place."""
    _, data = _cmdb_req(f"{base}{path}", prov, tok, "GET")
    rows = data.get("results" if prov == "netbox" else "rows") if isinstance(data, dict) else None
    if not (isinstance(rows, list) and rows and isinstance(rows[0], dict) and rows[0].get("id")):
        system = "NetBox" if prov == "netbox" else "Snipe-IT"
        raise KeyedError("cmdbErrMissing", f"{system}: {what} not found. Add it there first.", {"system": system, "what": what})
    return {"what": what.split(" ", 1)[0] if what.startswith("Site ") else what, "id": int(rows[0]["id"]),
            "name": str(rows[0].get("name") or rows[0].get("model") or rows[0].get("display") or rows[0]["id"])}


def _defaults(base: str, prov: str, tok: str, site: str) -> dict[str, dict[str, Any]]:
    """What a new device needs there and the map does not know. The preview shows the names."""
    if prov == "netbox":
        named = bool(site) and site != "default"
        where = f"slug={urllib.parse.quote(site)}" if named else "limit=1"
        return {"site": _pick(base, prov, tok, f"/api/dcim/sites/?{where}", f"Site {site}" if named else "Site"),
                "device_type": _pick(base, prov, tok, "/api/dcim/device-types/?limit=1", "Device type"),
                "role": _pick(base, prov, tok, "/api/dcim/device-roles/?limit=1", "Device role")}
    return {"status_id": _pick(base, prov, tok, "/api/v1/statuslabels?limit=1", "Status label"),
            "model_id": _pick(base, prov, tok, "/api/v1/models?limit=1", "Asset model")}


def fetch_cmdb_options(saved: dict[str, Any]) -> dict[str, Any]:
    """Fetch available device types & roles (NetBox) or models & status labels (Snipe-IT) for per-category mapping."""
    prov, base, tok, _site = _cmdb_creds(saved)
    def _list(path: str) -> list[dict[str, Any]]:
        _, data = _cmdb_req(f"{base}{path}", prov, tok, "GET")
        rows = data.get("results" if prov == "netbox" else "rows") if isinstance(data, dict) else []
        return [
            {"id": int(r["id"]), "name": str(r.get("name") or r.get("model") or r.get("display") or r["id"])}
            for r in (rows or []) if isinstance(r, dict) and r.get("id")
        ]
    if prov == "netbox":
        return {"ok": True, "provider": prov, "device_types": _list("/api/dcim/device-types/?limit=100"), "roles": _list("/api/dcim/device-roles/?limit=100")}
    return {"ok": True, "provider": prov, "models": _list("/api/v1/models?limit=100"), "statuses": _list("/api/v1/statuslabels?limit=100")}


def _assign_netbox_ip(base: str, tok: str, device_id: str, ip_addr: str) -> dict[str, Any]:
    """Create a management interface and assign the device's IP address as primary_ip4 / primary_ip6 in NetBox."""
    import ipaddress
    if not device_id or not ip_addr:
        return {}
    ip_obj = ipaddress.ip_address(ip_addr.split("/")[0].strip())
    cidr = f"{ip_obj}/{'128' if ip_obj.version == 6 else '32'}"
    _, iface_res = _cmdb_req(f"{base}/api/dcim/interfaces/", "netbox", tok, "POST", {
        "device": int(device_id),
        "name": "mgmt0",
        "type": "other",
    })
    iface_id = (iface_res or {}).get("id")
    ip_payload: dict[str, Any] = {"address": cidr}
    if iface_id:
        ip_payload["assigned_object_type"] = "dcim.interface"
        ip_payload["assigned_object_id"] = int(iface_id)
    _, ip_res = _cmdb_req(f"{base}/api/ipam/ip-addresses/", "netbox", tok, "POST", ip_payload)
    ip_id = (ip_res or {}).get("id")
    if ip_id:
        key = "primary_ip6" if ip_obj.version == 6 else "primary_ip4"
        _cmdb_req(f"{base}/api/dcim/devices/{urllib.parse.quote(str(device_id), safe='')}/", "netbox", tok, "PATCH", {key: int(ip_id)})
    return {"ip": cidr, "ip_id": ip_id}


def preview_cmdb_push(data_dir: Path, saved: dict[str, Any], topology: dict[str, Any], device_ids: list[str]) -> dict[str, Any]:
    """Preview which chosen devices will be created, which fields will be updated, and which remote edits are protected."""
    prov, base, tok, site = _cmdb_creds(saved)
    chosen = select_topology_nodes(topology, device_ids)
    if not chosen:
        return {"ok": False, "error_key": "cmdbPickDevsTitle", "error": "Choose devices to send"}
    remote = _cmdb_devices(prov, base, tok, site)
    cat_map = get_cmdb_config(saved).get("categoryMappings") or {}
    allowed_fields = ("name", "serial", "notes")
    creates: list[dict[str, Any]] = []
    updates: list[dict[str, Any]] = []
    skipped_edits: list[dict[str, Any]] = []
    unchanged: list[dict[str, Any]] = []

    for node in chosen:
        nid = str(node.get("id") or "")
        cat = str(node.get("category") or "other").strip().lower()
        desired = node_desired_fields(node)
        baseline = get_device_baseline(data_dir, f"{prov}@{base}", nid)
        rem = match_remote_record(node, baseline, remote)
        if rem is None:
            fields = {k: desired[k] for k in allowed_fields if desired.get(k)}
            if prov == "netbox" and desired.get("ip"):
                fields["ip"] = desired["ip"]
            creates.append({
                "node_id": nid,
                "label": desired["name"],
                "category": cat,
                "mapping": dict(cat_map.get(cat) or {}),
                "fields": fields,
            })
            continue
        to_upd, skipped = plan_field_updates(desired, rem, baseline.get("fields") or {}, allowed_fields)
        for sk in skipped:
            skipped_edits.append({"node_id": nid, "label": desired["name"], "remote_id": rem["id"], **sk})
        if to_upd:
            updates.append({"node_id": nid, "label": desired["name"], "remote_id": rem["id"], "fields": to_upd})
        elif not skipped:
            unchanged.append({"node_id": nid, "label": desired["name"], "remote_id": rem["id"]})

    return {
        "ok": True,
        "provider": prov,
        "defaults": _defaults(base, prov, tok, site) if creates else {},
        "selectedCount": len(chosen),
        "creates": creates,
        "updates": updates,
        "skippedRemoteEdits": skipped_edits,
        "unchanged": unchanged,
    }


def apply_cmdb_push(data_dir: Path, saved: dict[str, Any], topology: dict[str, Any], device_ids: list[str], actor: str = "admin") -> dict[str, Any]:
    """Create and update chosen devices in NetBox or Snipe-IT, never overwriting remotely edited fields."""
    prov, base, tok, site = _cmdb_creds(saved)
    plan = preview_cmdb_push(data_dir, saved, topology, device_ids)
    if not plan.get("ok"):
        return plan

    created: list[dict[str, Any]] = []
    updated: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    defaults = {k: v["id"] for k, v in plan["defaults"].items()}

    for item in plan["creates"]:
        nid = item["node_id"]
        f = item["fields"]
        item_map = item.get("mapping") if isinstance(item.get("mapping"), dict) else {}
        try:
            if prov == "netbox":
                nb_ids = {**defaults, **{k: v for k, v in item_map.items() if k in ("device_type", "role")}}
                payload = {
                    "name": f.get("name") or nid,
                    "serial": f.get("serial", ""),
                    "comments": f.get("notes", ""),
                    **nb_ids,
                }
                _, res = _cmdb_req(f"{base}/api/dcim/devices/", prov, tok, "POST", payload)
                rid = str((res or {}).get("id") or "")
                ip_info: dict[str, Any] = {}
                if rid and f.get("ip"):
                    try:
                        ip_info = _assign_netbox_ip(base, tok, rid, str(f["ip"]))
                    except Exception as ip_exc:
                        ip_info = {"ip_warning": why(ip_exc)}
            else:
                sn_ids = {**defaults, **{k: v for k, v in item_map.items() if k in ("model_id", "status_id")}}
                payload = {
                    "name": f.get("name") or nid,
                    "asset_tag": f"Z9-{nid}"[:190],
                    "serial": f.get("serial", ""),
                    "notes": f.get("notes", ""),
                    **sn_ids,
                }
                _, res = _cmdb_req(f"{base}/api/v1/hardware", prov, tok, "POST", payload)
                if isinstance(res, dict) and str(res.get("status") or "") == "error":
                    raise ValueError(str(res.get("messages") or "Snipe-IT error"))
                rid = str(((res or {}).get("payload") or {}).get("id") or (res or {}).get("id") or "")
                ip_info = {}
            save_device_baseline(data_dir, f"{prov}@{base}", nid, rid, {k: v for k, v in f.items() if k != "ip"})
            created.append({"node_id": nid, "label": item["label"], "remote_id": rid, **ip_info})
        except Exception as exc:
            errors.append({"node_id": nid, "label": item["label"], "action": "create", "error": why(exc)})

    for item in plan["updates"]:
        nid, rid, f = item["node_id"], item["remote_id"], item["fields"]
        try:
            if prov == "netbox":
                patch: dict[str, Any] = {}
                if "name" in f:
                    patch["name"] = f["name"]
                if "serial" in f:
                    patch["serial"] = f["serial"]
                if "notes" in f:
                    patch["comments"] = f["notes"]
                _cmdb_req(f"{base}/api/dcim/devices/{urllib.parse.quote(rid, safe='')}/", prov, tok, "PATCH", patch)
            else:
                patch = {k: v for k, v in f.items() if k in ("name", "serial", "notes")}
                _, res = _cmdb_req(f"{base}/api/v1/hardware/{urllib.parse.quote(rid, safe='')}", prov, tok, "PATCH", patch)
                if isinstance(res, dict) and str(res.get("status") or "") == "error":
                    raise ValueError(str(res.get("messages") or "Snipe-IT error"))
            save_device_baseline(data_dir, f"{prov}@{base}", nid, rid, f)
            updated.append({"node_id": nid, "label": item["label"], "remote_id": rid, "fields": list(f.keys())})
        except Exception as exc:
            errors.append({"node_id": nid, "label": item["label"], "action": "update", "error": why(exc)})

    append_audit(data_dir, "cmdb_push_applied", actor=actor, detail=f"{prov}: created={len(created)}, updated={len(updated)}, protected={len(plan['skippedRemoteEdits'])}, errors={len(errors)}")
    return {
        "ok": len(errors) == 0,
        "provider": prov,
        "created": created,
        "updated": updated,
        "skippedRemoteEdits": plan["skippedRemoteEdits"],
        "errors": errors,
        **sent_summary(created, updated, errors),
    }


def route_v49_cmdb_get(req: Any) -> None:
    req.send(200, get_cmdb_config(req.settings()))


def route_v49_cmdb_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_cmdb_config(cur, body)))


def route_v49_cmdb_push_preview(req: Any) -> None:
    if not req.http._report_admin_ok():
        req.send(403, {"ok": False, "error_key": "cmdbNeedAdmin", "error": "Only an administrator can send devices."})
        return
    body = req.body(allow_empty=False)
    ids = body.get("deviceIds") if isinstance(body.get("deviceIds"), list) else []
    req.send_result(preview_cmdb_push(req.data_dir, req.settings(), req.topology(), [str(x) for x in ids]))


def route_v49_cmdb_push_apply(req: Any) -> None:
    if not req.http._report_admin_ok():
        req.send(403, {"ok": False, "error_key": "cmdbNeedAdmin", "error": "Only an administrator can send devices."})
        return
    body = req.body(allow_empty=False)
    actor = confirmed_actor(req, body)
    if not actor:
        return
    ids = body.get("deviceIds") if isinstance(body.get("deviceIds"), list) else []
    req.send_result(apply_cmdb_push(req.data_dir, req.settings(), req.topology(), [str(x) for x in ids], actor=actor))


def route_v49_cmdb_test(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, test_cmdb_connection(req.settings()))


def route_v49_cmdb_sync(req: Any) -> None:
    req.body(allow_empty=True)
    res = compare_cmdb(req.settings(), req.topology())

    def _note(latest: dict[str, Any]) -> None:
        if isinstance(latest.get("v49Cmdb"), dict):
            latest["v49Cmdb"].update({"lastSyncAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "lastSyncSummary": res["summary"]})
    req.update_settings(_note)
    req.send(200, res)


def route_v49_cmdb_options(req: Any) -> None:
    req.send(200, fetch_cmdb_options(req.settings()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v49/cmdb/config", route_v49_cmdb_get, "integrations"),
    ("GET", "/api/v49/cmdb/options", route_v49_cmdb_options, "integrations"),
    ("POST", "/api/v49/cmdb/config", route_v49_cmdb_save, "integrations"),
    ("POST", "/api/v49/cmdb/test", route_v49_cmdb_test, "integrations"),
    ("POST", "/api/v49/cmdb/sync", route_v49_cmdb_sync, "integrations"),
    ("POST", "/api/v49/cmdb/push-preview", route_v49_cmdb_push_preview, "integrations"),
    ("POST", "/api/v49/cmdb/push-apply", route_v49_cmdb_push_apply, "integrations"),
]
