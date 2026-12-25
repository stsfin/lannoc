"""Atlassian JSM Assets: which devices on the map it knows, and which objects are missing here. Nothing is written there."""
from __future__ import annotations

import base64
import json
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
from lannoc_common import KeyedError, append_audit, node_ips, number_between, secret_hint
from lannoc_rmm_endpoint_tools import confirmed_actor

_DEFAULT_URL = "https://api.atlassian.com"


def _cfg(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v50JsmAssets")
    return raw if isinstance(raw, dict) else {}


def get_jsm_assets_config(saved: dict[str, Any], admin: bool = True) -> dict[str, Any]:
    cfg = _cfg(saved)
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "baseUrl": str(cfg.get("baseUrl") or _DEFAULT_URL),
        "workspaceId": str(cfg.get("workspaceId") or "") if admin else "",
        "schemaId": str(cfg.get("schemaId") or "1"),
        "objectTypeId": str(cfg.get("objectTypeId") or ""),
        "email": str(cfg.get("email") or "") if admin else "",
        "apiTokenMasked": secret_hint(str(cfg.get("apiToken") or "")) if admin else "",
        "hasToken": bool(cfg.get("apiToken")),
    }


def save_jsm_assets_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cfg = {k: v for k, v in _cfg(saved).items() if k not in ("autoLinkTickets", "lastSyncAt", "lastSyncSummary")}  # never did anything
    if "enabled" in body:
        cfg["enabled"] = bool(body.get("enabled"))
    for k in ("baseUrl", "workspaceId", "schemaId", "objectTypeId", "email"):
        if k in body:
            cfg[k] = str(body.get(k) or "").strip().rstrip("/")
    for k in ("schemaId", "objectTypeId"):  # they become part of a query
        if cfg.get(k):
            cfg[k] = str(int(number_between(k, cfg[k], 1, 10**9)))
    new_tok = str(body.get("apiToken") or "").strip()
    if new_tok and not new_tok.startswith("••"):
        cfg["apiToken"] = new_tok
    saved["v50JsmAssets"] = cfg
    return get_jsm_assets_config(saved)


def _call(cfg: dict[str, Any], path: str, payload: dict[str, Any] | None = None, method: str | None = None) -> dict[str, Any]:
    from lannoc_secret_refs import resolve_secret
    ws = str(cfg.get("workspaceId") or "").strip()
    if not ws or not cfg.get("apiToken"):
        raise KeyedError("caNotSet", "Not set up")
    base = str(cfg.get("baseUrl") or _DEFAULT_URL).rstrip("/")
    if not base.lower().startswith(("https://", "http://")):
        raise ValueError("The address must start with https://")
    auth = base64.b64encode(f"{str(cfg.get('email') or '').strip()}:{resolve_secret(str(cfg['apiToken']))}".encode("utf-8")).decode("ascii")
    http_method = method or ("GET" if payload is None else "POST")
    req = urllib.request.Request(f"{base}/jsm/assets/workspace/{urllib.parse.quote(ws, safe='')}/v1/{path}",
                                 data=None if payload is None else json.dumps(payload).encode("utf-8"), method=http_method,
                                 headers={"Authorization": f"Basic {auth}", "Accept": "application/json", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace") or "{}")
    except urllib.error.HTTPError as exc:
        raise ValueError(f"JSM Assets: HTTP {exc.code} {exc.reason}") from exc
    except (OSError, ValueError) as exc:
        raise ValueError(f"JSM Assets: {getattr(exc, 'reason', exc)}") from exc
    return data if isinstance(data, dict) else {"values": data} if isinstance(data, list) else {}


def test_jsm_assets_connection(saved: dict[str, Any]) -> dict[str, Any]:
    vals = _call(_cfg(saved), "objectschema/list").get("values") or []
    return {"ok": True, "schemaCount": len(vals), "schemas": [{"id": s.get("id"), "name": s.get("name")} for s in vals[:10]]}


def _objects(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    query = f"objectSchemaId = {cfg.get('schemaId') or '1'}" + (f" AND objectTypeId = {cfg['objectTypeId']}" if cfg.get("objectTypeId") else "")
    out: list[dict[str, Any]] = []
    while len(out) < 10_000:
        res = _call(cfg, f"object/aql?startAt={len(out)}&maxResults=100&includeAttributes=true", {"qlQuery": query})
        rows = [r for r in res.get("values") or [] if isinstance(r, dict)]
        out.extend(rows)
        if not rows or res.get("isLast") is True or ("isLast" not in res and len(out) >= int(res.get("total") or 0)):
            break
    return out


def _names(text: str) -> set[tuple[str, str]]:
    n = text.strip().lower()
    return {("name", x) for x in (n, n.split(".")[0]) if x}


def compare_jsm_assets(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    """Matches by name, or by an address, MAC or serial number found in any attribute of the object."""
    there = []
    for o in _objects(_cfg(saved)):
        label = str(o.get("label") or o.get("objectKey") or "")
        vals = {str(v.get("value") or v.get("displayValue") or "").strip().lower() for a in o.get("attributes") or [] if isinstance(a, dict)
                for v in a.get("objectAttributeValues") or [] if isinstance(v, dict)}
        there.append((label, _names(label) | {("value", v.split("/")[0]) for v in vals if v}))
    known = set().union(*(m for _, m in there)) if there else set()
    here: set[tuple[str, str]] = set()
    only_map: list[str] = []
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    for n in nodes:
        asset = n.get("asset") if isinstance(n.get("asset"), dict) else {}
        label = str(n.get("label") or n.get("id") or "")
        marks = _names(label) | {("value", str(v).strip().lower()) for v in (*node_ips(n), n.get("mac"), asset.get("serial")) if str(v or "").strip()}
        here |= marks
        if not marks & known:
            only_map.append(label)
    only_there = [label for label, m in there if not m & here]
    both = len(nodes) - len(only_map)
    return {"ok": True, "mapCount": len(nodes), "remoteCount": len(there), "matchCount": both,
            "onlyOnMap": only_map[:200], "onlyOnMapCount": len(only_map), "onlyThere": only_there[:200], "onlyThereCount": len(only_there),
            "summary": f"JSM Assets: {both} in both · {len(only_map)} only on the map · {len(only_there)} only in JSM Assets"}


def _place(cfg: dict[str, Any]) -> str:
    return f"jsm@{cfg.get('workspaceId')}"


def _jsm_attr_map(cfg: dict[str, Any]) -> tuple[str, dict[str, str]]:
    """Return (objectTypeId, {canonical_field: objectTypeAttributeId}) from JSM Assets schema."""
    ot_id = str(cfg.get("objectTypeId") or "").strip()
    if not ot_id:
        raise ValueError("Object Type ID is required in JSM Assets settings before creating or updating objects.")
    raw = _call(cfg, f"objecttype/{urllib.parse.quote(ot_id, safe='')}/attributes")
    attrs = raw.get("values") if isinstance(raw.get("values"), list) else []
    mapping: dict[str, str] = {}
    aliases = {
        "name": ("name", "hostname", "label"),
        "serial": ("serial", "serial number", "serialnumber"),
        "ip": ("ip", "ip address", "ipaddress"),
        "mac": ("mac", "mac address", "macaddress"),
        "notes": ("notes", "description", "comments"),
    }
    for a in attrs:
        if not isinstance(a, dict) or not a.get("id"):
            continue
        aname = str(a.get("name") or "").strip().lower()
        for canon, names in aliases.items():
            if canon not in mapping and aname in names:
                mapping[canon] = str(a["id"])
        if a.get("label") is True:  # the attribute that names the object, whatever it is called
            mapping["name"] = str(a["id"])
    if "name" not in mapping:
        raise KeyedError("cmdbErrMissing", "JSM Assets: Name not found. Add it there first.", {"system": "JSM Assets", "what": "Name"})
    return ot_id, mapping


def _extract_jsm_remote_rows(cfg: dict[str, Any], attr_map: dict[str, str]) -> list[dict[str, str]]:
    rev = {aid: canon for canon, aid in attr_map.items()}
    rows: list[dict[str, str]] = []
    for o in _objects(cfg):
        rec: dict[str, str] = {"id": str(o.get("id") or ""), "name": str(o.get("label") or ""), "serial": "", "ip": "", "mac": "", "notes": ""}
        for a in (o.get("attributes") or []):
            if not isinstance(a, dict):
                continue
            aid = str(a.get("objectTypeAttributeId") or "")
            canon = rev.get(aid)
            if not canon:
                continue
            vals = a.get("objectAttributeValues") or []
            if vals and isinstance(vals[0], dict):
                rec[canon] = str(vals[0].get("value") or vals[0].get("displayValue") or "").strip()
        rows.append(rec)
    return rows


def preview_jsm_push(data_dir: Path, saved: dict[str, Any], topology: dict[str, Any], device_ids: list[str]) -> dict[str, Any]:
    """Preview creates, safe field updates, and protected remote edits for Atlassian JSM Assets."""
    cfg = _cfg(saved)
    chosen = select_topology_nodes(topology, device_ids)
    if not chosen:
        return {"ok": False, "error_key": "cmdbPickDevsTitle", "error": "Choose devices to send"}
    ot_id, attr_map = _jsm_attr_map(cfg)
    remote = _extract_jsm_remote_rows(cfg, attr_map)
    allowed_fields = tuple(k for k in ("name", "serial", "ip", "mac", "notes") if k in attr_map)
    creates: list[dict[str, Any]] = []
    updates: list[dict[str, Any]] = []
    skipped_edits: list[dict[str, Any]] = []
    unchanged: list[dict[str, Any]] = []

    for node in chosen:
        nid = str(node.get("id") or "")
        desired = node_desired_fields(node)
        baseline = get_device_baseline(data_dir, _place(cfg), nid)
        rem = match_remote_record(node, baseline, remote)
        if rem is None:
            fields = {k: desired[k] for k in allowed_fields if desired.get(k)}
            creates.append({"node_id": nid, "label": desired["name"], "fields": fields})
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
        "provider": "jsm",
        "objectTypeId": ot_id,
        "selectedCount": len(chosen),
        "creates": creates,
        "updates": updates,
        "skippedRemoteEdits": skipped_edits,
        "unchanged": unchanged,
    }


def apply_jsm_push(data_dir: Path, saved: dict[str, Any], topology: dict[str, Any], device_ids: list[str], actor: str = "admin") -> dict[str, Any]:
    """Create and update chosen devices in Atlassian JSM Assets, never overwriting remotely edited attributes."""
    cfg = _cfg(saved)
    ot_id, attr_map = _jsm_attr_map(cfg)
    plan = preview_jsm_push(data_dir, saved, topology, device_ids)
    if not plan.get("ok"):
        return plan

    created: list[dict[str, Any]] = []
    updated: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    def _to_attrs(fields: dict[str, str]) -> list[dict[str, Any]]:
        return [
            {"objectTypeAttributeId": attr_map[k], "objectAttributeValues": [{"value": v}]}
            for k, v in fields.items()
            if k in attr_map
        ]

    for item in plan["creates"]:
        nid, f = item["node_id"], item["fields"]
        try:
            res = _call(cfg, "object/create", {"objectTypeId": ot_id, "attributes": _to_attrs(f)}, method="POST")
            rid = str(res.get("id") or "")
            save_device_baseline(data_dir, _place(cfg), nid, rid, f)
            created.append({"node_id": nid, "label": item["label"], "remote_id": rid})
        except Exception as exc:
            errors.append({"node_id": nid, "label": item["label"], "action": "create", "error": why(exc)})

    for item in plan["updates"]:
        nid, rid, f = item["node_id"], item["remote_id"], item["fields"]
        try:
            _call(cfg, f"object/{urllib.parse.quote(rid, safe='')}", {"objectTypeId": ot_id, "attributes": _to_attrs(f)}, method="PUT")
            save_device_baseline(data_dir, _place(cfg), nid, rid, f)
            updated.append({"node_id": nid, "label": item["label"], "remote_id": rid, "fields": list(f.keys())})
        except Exception as exc:
            errors.append({"node_id": nid, "label": item["label"], "action": "update", "error": why(exc)})

    append_audit(data_dir, "jsm_assets_push_applied", actor=actor, detail=f"jsm: created={len(created)}, updated={len(updated)}, protected={len(plan['skippedRemoteEdits'])}, errors={len(errors)}")
    return {
        "ok": len(errors) == 0,
        "provider": "jsm",
        "created": created,
        "updated": updated,
        "skippedRemoteEdits": plan["skippedRemoteEdits"],
        "errors": errors,
        **sent_summary(created, updated, errors),
    }


def _route_push_preview(req: Any) -> None:
    if not req.http._report_admin_ok():
        req.send(403, {"ok": False, "error_key": "cmdbNeedAdmin", "error": "Only an administrator can send devices."})
        return
    body = req.body(allow_empty=False)
    ids = body.get("deviceIds") if isinstance(body.get("deviceIds"), list) else []
    req.send_result(preview_jsm_push(req.data_dir, req.settings(), req.topology(), [str(x) for x in ids]))


def _route_push_apply(req: Any) -> None:
    if not req.http._report_admin_ok():
        req.send(403, {"ok": False, "error_key": "cmdbNeedAdmin", "error": "Only an administrator can send devices."})
        return
    body = req.body(allow_empty=False)
    actor = confirmed_actor(req, body)
    if not actor:
        return
    ids = body.get("deviceIds") if isinstance(body.get("deviceIds"), list) else []
    req.send_result(apply_jsm_push(req.data_dir, req.settings(), req.topology(), [str(x) for x in ids], actor=actor))


def _route_config_get(req: Any) -> None:
    req.send(200, get_jsm_assets_config(req.settings(), admin=req.is_admin()))


def _route_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, req.update_settings(lambda cur: save_jsm_assets_config(cur, body)))


def _route_test(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, test_jsm_assets_connection(req.settings()))


def _route_compare(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, compare_jsm_assets(req.settings(), req.topology()))


ROUTES = [
    ("GET",  "/api/v50/jsm-assets/config", _route_config_get,  None),
    ("POST", "/api/v50/jsm-assets/config", _route_config_post, None),
    ("POST", "/api/v50/jsm-assets/test",   _route_test,        None),
    ("POST", "/api/v50/jsm-assets/sync",         _route_compare,      None),
    ("POST", "/api/v50/jsm-assets/push-preview", _route_push_preview, None),
    ("POST", "/api/v50/jsm-assets/push-apply",   _route_push_apply,   None),
]
