"""Atlassian JSM Assets: which devices on the map it knows, and which objects are missing here. Nothing is written there."""
from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from lannoc_common import KeyedError, node_ips, number_between

_DEFAULT_URL = "https://api.atlassian.com"


def _cfg(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v50JsmAssets")
    return raw if isinstance(raw, dict) else {}


def get_jsm_assets_config(saved: dict[str, Any], admin: bool = True) -> dict[str, Any]:
    from lannoc_automation import _mask
    cfg = _cfg(saved)
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "baseUrl": str(cfg.get("baseUrl") or _DEFAULT_URL),
        "workspaceId": str(cfg.get("workspaceId") or "") if admin else "",
        "schemaId": str(cfg.get("schemaId") or "1"),
        "objectTypeId": str(cfg.get("objectTypeId") or ""),
        "email": str(cfg.get("email") or "") if admin else "",
        "apiTokenMasked": _mask(str(cfg.get("apiToken") or "")) if admin else "",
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


def _call(cfg: dict[str, Any], path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    from lannoc_automation import resolve_secret
    ws = str(cfg.get("workspaceId") or "").strip()
    if not ws or not cfg.get("apiToken"):
        raise KeyedError("caNotSet", "Not set up")
    base = str(cfg.get("baseUrl") or _DEFAULT_URL).rstrip("/")
    if not base.lower().startswith(("https://", "http://")):
        raise ValueError("The address must start with https://")
    auth = base64.b64encode(f"{str(cfg.get('email') or '').strip()}:{resolve_secret(str(cfg['apiToken']))}".encode("utf-8")).decode("ascii")
    req = urllib.request.Request(f"{base}/jsm/assets/workspace/{urllib.parse.quote(ws, safe='')}/v1/{path}",
                                 data=None if payload is None else json.dumps(payload).encode("utf-8"), method="GET" if payload is None else "POST",
                                 headers={"Authorization": f"Basic {auth}", "Accept": "application/json", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace") or "{}")
    except urllib.error.HTTPError as exc:
        raise ValueError(f"JSM Assets: HTTP {exc.code} {exc.reason}") from exc
    except (OSError, ValueError) as exc:
        raise ValueError(f"JSM Assets: {getattr(exc, 'reason', exc)}") from exc
    return data if isinstance(data, dict) else {}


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
    ("POST", "/api/v50/jsm-assets/sync",   _route_compare,     None),
]
