"""NetBox and Snipe-IT (/api/v49/cmdb/*): compares the map with the inventory there."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from lannoc_common import node_ips, secret_hint


def _resolve_secret_cfg(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    from lannoc_secret_refs import resolve_secret
    return resolve_secret(s)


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
    """Name, address and serial number of every device in NetBox or asset in Snipe-IT."""
    out: list[dict[str, str]] = []
    while len(out) < 10_000:
        if prov == "netbox":
            where = f"&site={urllib.parse.quote(site)}" if site and site != "default" else ""
            _, res = _cmdb_req(f"{base}/api/dcim/devices/?limit=250&offset={len(out)}{where}", prov, tok)
            rows = [{"name": str(r.get("name") or ""), "ip": str((r.get("primary_ip") or {}).get("address") or "").split("/")[0],
                     "serial": str(r.get("serial") or "")} for r in res.get("results") or []]
            total = int(res.get("count") or 0)
        else:
            _, res = _cmdb_req(f"{base}/api/v1/hardware?limit=250&offset={len(out)}", prov, tok)
            if str(res.get("status") or "") == "error":  # Snipe-IT reports a refusal with status 200
                raise ValueError(f"Snipe-IT: {res.get('messages') or 'error'}")
            rows = [{"name": str(r.get("name") or ""), "ip": "", "serial": str(r.get("serial") or "")} for r in res.get("rows") or []]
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


def route_v49_cmdb_get(req: Any) -> None:
    req.send(200, get_cmdb_config(req.settings()))


def route_v49_cmdb_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_cmdb_config(cur, body)))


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


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v49/cmdb/config", route_v49_cmdb_get, "integrations"),
    ("POST", "/api/v49/cmdb/config", route_v49_cmdb_save, "integrations"),
    ("POST", "/api/v49/cmdb/test", route_v49_cmdb_test, "integrations"),
    ("POST", "/api/v49/cmdb/sync", route_v49_cmdb_sync, "integrations"),
]
