"""The firewall matrix (/api/v45/fw-matrix*): your VLAN notes compared against live rules read from OPNsense, pfSense, UniFi, and MikroTik RouterOS."""
from __future__ import annotations

import base64
import json
import re
import ssl
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List

from z9_common import exact_now_iso, load_nodes, read_json as _read_json, write_json as _write_json, url_host

SUPPORTED_FW_TYPES = ("opnsense", "pfsense", "unifi", "routeros")


def _fw_file(data_dir: Path) -> Path:
    return data_dir / "v45_fw_matrix.json"


def _fw_live_file(data_dir: Path) -> Path:
    return data_dir / "v45_fw_matrix_live.json"


def _norm_zone(raw: Any) -> str:
    """Normalize a VLAN / interface / zone string for comparison."""
    s = str(raw or "").strip()
    if not s or s.lower() in ("any", "*", "all", "0.0.0.0/0", "::/0"):
        return "ANY"
    m = re.match(r"^(?:vlan[\s_-]*)(\d+)$", s, re.I)
    if m:
        return f"VLAN {m.group(1)}"
    return s[:48]


def _zone_key(raw: Any) -> str:
    """Canonical lowercase key so 'VLAN 10', 'vlan10', and '10' match each other."""
    s = _norm_zone(raw).lower()
    m = re.match(r"^vlan\s+(\d+)$", s)
    if m:
        return f"vlan:{m.group(1)}"
    if s.isdigit():
        return f"vlan:{s}"
    return re.sub(r"[\s_-]+", "", s)


def _norm_action(raw: Any, ports: str = "") -> str:
    a = str(raw or "").strip().lower()
    if a in ("block", "drop", "reject", "deny"):
        return "block"
    p = str(ports or "").strip().upper()
    if a in ("limited",):
        return "limited"
    if p and p not in ("ANY", "*", "ALL"):
        return "limited"
    return "allow"


def _fmt_ports(proto: Any, port: Any) -> str:
    pr = str(proto or "").strip().upper()
    pt = str(port or "").strip()
    if pr in ("", "ANY", "ALL", "*"):
        pr = ""
    if pt.lower() in ("", "any", "all", "*"):
        pt = ""
    if pr and pt:
        return f"{pr} {pt}"[:80]
    if pt:
        return pt[:80]
    if pr:
        return pr[:80]
    return "ANY"


def _http_json(
    url: str,
    headers: dict[str, str] | None = None,
    verify_ssl: bool = False,
    timeout: float = 10.0,
) -> Any:
    req = urllib.request.Request(url, headers=headers or {"Accept": "application/json"}, method="GET")
    ctx = None
    if url.startswith("https://"):
        ctx = ssl.create_default_context()
        if not verify_ssl:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw.strip() else {}


def _base_url(dev: dict[str, Any], default_port: int = 443) -> str:
    scheme = "https" if dev.get("https", True) else "http"
    host = str(dev.get("host") or "").strip()
    port = int(dev.get("port") or (default_port if scheme == "https" else 80))
    return f"{scheme}://{url_host(host)}:{port}"


def _read_opnsense_rules(dev: dict[str, Any], fetch_fn: Callable[..., Any] | None = None) -> list[dict[str, Any]]:
    fetch = fetch_fn or _http_json
    user = str(dev.get("user") or dev.get("username") or "").strip()
    pw = str(dev.get("password") or dev.get("secret") or "").strip()
    if not user or not pw:
        raise ValueError("OPNsense API key and secret are required")
    auth = base64.b64encode(f"{user}:{pw}".encode("utf-8")).decode("ascii")
    hdrs = {"Authorization": f"Basic {auth}", "Accept": "application/json"}
    base = _base_url(dev, 443)
    verify = bool(dev.get("verifySsl", False))
    data = None
    last_err: Exception | None = None
    for ep in ("/api/firewall/filter/searchRule", "/api/firewall/filter_base/searchRule"):
        try:
            data = fetch(f"{base}{ep}", headers=hdrs, verify_ssl=verify)
            if isinstance(data, dict) and isinstance(data.get("rows"), list):
                break
        except Exception as exc:
            last_err = exc
    if not isinstance(data, dict) or not isinstance(data.get("rows"), list):
        raise RuntimeError(f"OPNsense firewall rule API unavailable: {last_err or 'empty response'}")
    dev_name = str(dev.get("name") or dev.get("host") or "OPNsense")
    out: list[dict[str, Any]] = []
    for idx, r in enumerate(data["rows"][:250]):
        if not isinstance(r, dict):
            continue
        if str(r.get("enabled", "1")).strip().lower() in ("0", "false", "no"):
            continue
        ports = _fmt_ports(r.get("protocol"), r.get("destination_port"))
        src = _norm_zone(r.get("source_net") or r.get("interface"))
        dst = _norm_zone(r.get("destination_net"))
        out.append({
            "id": f"live-opn-{r.get('uuid') or idx}",
            "srcVlan": src,
            "dstVlan": dst,
            "action": _norm_action(r.get("action"), ports),
            "ports": ports,
            "source": "opnsense",
            "device": dev_name,
            "note": str(r.get("description") or "").strip()[:140],
        })
    return out


def _read_pfsense_rules(dev: dict[str, Any], fetch_fn: Callable[..., Any] | None = None) -> list[dict[str, Any]]:
    fetch = fetch_fn or _http_json
    user = str(dev.get("user") or dev.get("username") or "").strip()
    pw = str(dev.get("password") or dev.get("secret") or "").strip()
    if not pw:
        raise ValueError("pfSense API key is required")
    hdrs = {"X-API-Key": pw, "Authorization": f"Bearer {pw}", "Accept": "application/json"}
    if user:
        hdrs["Authorization"] = f"{user} {pw}" if " " not in user else f"Bearer {pw}"
    base = _base_url(dev, 443)
    verify = bool(dev.get("verifySsl", False))
    items: list[dict[str, Any]] | None = None
    last_err: Exception | None = None
    for ep in ("/api/v2/firewall/rules", "/api/v1/firewall/rule"):
        try:
            resp = fetch(f"{base}{ep}", headers=hdrs, verify_ssl=verify)
            if isinstance(resp, dict) and isinstance(resp.get("data"), list):
                items = resp["data"]
                break
        except Exception as exc:
            last_err = exc
    if items is None:
        raise RuntimeError(f"pfSense firewall rule API unavailable: {last_err or 'empty response'}")
    dev_name = str(dev.get("name") or dev.get("host") or "pfSense")
    out: list[dict[str, Any]] = []
    for idx, r in enumerate(items[:250]):
        if not isinstance(r, dict) or r.get("disabled"):
            continue
        src_raw = r.get("source")
        if isinstance(src_raw, dict):
            src_raw = src_raw.get("network") or src_raw.get("address") or r.get("interface")
        dst_raw = r.get("destination")
        dst_port = r.get("destination_port") or ""
        if isinstance(dst_raw, dict):
            dst_port = dst_port or dst_raw.get("port") or ""
            dst_raw = dst_raw.get("network") or dst_raw.get("address")
        ports = _fmt_ports(r.get("protocol"), dst_port)
        out.append({
            "id": f"live-pfs-{r.get('id') or r.get('tracker') or idx}",
            "srcVlan": _norm_zone(src_raw or r.get("interface")),
            "dstVlan": _norm_zone(dst_raw),
            "action": _norm_action(r.get("type") or r.get("action"), ports),
            "ports": ports,
            "source": "pfsense",
            "device": dev_name,
            "note": str(r.get("descr") or "").strip()[:140],
        })
    return out


def _parse_unifi_rules(
    nets: list[dict[str, Any]],
    rules: list[dict[str, Any]],
    dev_name: str,
) -> list[dict[str, Any]]:
    net_map: dict[str, str] = {}
    for n in nets or []:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("_id") or "").strip()
        if not nid:
            continue
        vlan = str(n.get("vlan") or "").strip()
        name = str(n.get("name") or "").strip()
        label = f"VLAN {vlan}" if vlan else (name or nid)
        net_map[nid] = label
    out: list[dict[str, Any]] = []
    for idx, r in enumerate((rules or [])[:250]):
        if not isinstance(r, dict) or r.get("enabled") is False:
            continue
        src_id = str(r.get("src_networkconf_id") or "").strip()
        dst_id = str(r.get("dst_networkconf_id") or "").strip()
        src = net_map.get(src_id) or r.get("src_address") or (
            "Guest" if "GUEST" in str(r.get("ruleset") or "").upper() else "ANY"
        )
        dst = net_map.get(dst_id) or r.get("dst_address") or "ANY"
        ports = _fmt_ports(r.get("protocol"), r.get("dst_port"))
        out.append({
            "id": f"live-unifi-{r.get('_id') or idx}",
            "srcVlan": _norm_zone(src),
            "dstVlan": _norm_zone(dst),
            "action": _norm_action(r.get("action"), ports),
            "ports": ports,
            "source": "unifi",
            "device": dev_name,
            "note": str(r.get("name") or r.get("ruleset") or "").strip()[:140],
        })
    return out


def _read_unifi_rules(dev: dict[str, Any], unifi_cls: Any = None) -> list[dict[str, Any]]:
    if unifi_cls is None:
        from z9_unifi import UnifiConsole
        unifi_cls = UnifiConsole
    console = unifi_cls(
        host=str(dev.get("host") or ""),
        port=int(dev.get("port") or 443),
        https=bool(dev.get("https", True)),
        verify_ssl=bool(dev.get("verifySsl", False)),
        user=str(dev.get("user") or ""),
        password=str(dev.get("password") or ""),
        site=str(dev.get("site") or "default"),
    )
    nets = console._ask("rest/networkconf")
    rules = console._ask("rest/firewallrule")
    dev_name = str(dev.get("name") or dev.get("host") or "UniFi")
    return _parse_unifi_rules(nets, rules, dev_name)


def _parse_routeros_rules(rows: list[dict[str, Any]], dev_name: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for idx, r in enumerate((rows or [])[:250]):
        if not isinstance(r, dict):
            continue
        if str(r.get("disabled") or "").lower() in ("true", "yes", "1"):
            continue
        chain = str(r.get("chain") or "").lower()
        if chain and chain != "forward":
            continue
        act_raw = str(r.get("action") or "accept").lower()
        if act_raw not in ("accept", "drop", "reject", "fasttrack-connection"):
            continue
        src = r.get("in-interface") or r.get("in-interface-list") or r.get("src-address") or "ANY"
        dst = r.get("out-interface") or r.get("out-interface-list") or r.get("dst-address") or "ANY"
        ports = _fmt_ports(r.get("protocol"), r.get("dst-port"))
        out.append({
            "id": f"live-ros-{r.get('.id') or idx}",
            "srcVlan": _norm_zone(src),
            "dstVlan": _norm_zone(dst),
            "action": _norm_action("allow" if act_raw in ("accept", "fasttrack-connection") else "block", ports),
            "ports": ports,
            "source": "routeros",
            "device": dev_name,
            "note": str(r.get("comment") or "").strip()[:140],
        })
    return out


def _read_routeros_rules(dev: dict[str, Any], fetch_fn: Callable[..., Any] | None = None) -> list[dict[str, Any]]:
    fetch = fetch_fn or _http_json
    dev_name = str(dev.get("name") or dev.get("host") or "MikroTik")
    mode = str(dev.get("mode") or "rest").lower()
    if mode == "api":
        from routeros_client import RouterOsClient, RouterOsConfig
        cfg = RouterOsConfig(
            host=str(dev.get("host") or ""),
            port=int(dev.get("port") or 8728),
            username=str(dev.get("user") or "admin"),
            password=str(dev.get("password") or ""),
            use_https=bool(dev.get("https", False)),
            verify_ssl=bool(dev.get("verifySsl", False)),
            mode="api",
        )
        rows = RouterOsClient(cfg)._api_query(["/ip/firewall/filter/print"])
        return _parse_routeros_rules(rows, dev_name)
    user = str(dev.get("user") or "admin").strip()
    pw = str(dev.get("password") or "")
    auth = base64.b64encode(f"{user}:{pw}".encode("utf-8")).decode("ascii")
    hdrs = {"Authorization": f"Basic {auth}", "Accept": "application/json"}
    base = _base_url(dev, 443)
    rows = fetch(f"{base}/rest/ip/firewall/filter", headers=hdrs, verify_ssl=bool(dev.get("verifySsl", False)))
    if not isinstance(rows, list):
        raise RuntimeError("RouterOS REST API did not return a rule list")
    return _parse_routeros_rules(rows, dev_name)


def compare_fw_matrix(manual_rules: list[dict[str, Any]], live_rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare user's documented VLAN notes against live firewall rules."""
    live_by_pair: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for lr in live_rules or []:
        pair = (_zone_key(lr.get("srcVlan")), _zone_key(lr.get("dstVlan")))
        live_by_pair.setdefault(pair, []).append(lr)

    manual_pairs: set[tuple[str, str]] = set()
    matches: list[dict[str, Any]] = []
    mismatches: list[dict[str, Any]] = []
    missing_live: list[dict[str, Any]] = []

    for mr in manual_rules or []:
        pair = (_zone_key(mr.get("srcVlan")), _zone_key(mr.get("dstVlan")))
        manual_pairs.add(pair)
        hits = live_by_pair.get(pair) or []
        if not hits:
            missing_live.append({
                "srcVlan": mr.get("srcVlan"),
                "dstVlan": mr.get("dstVlan"),
                "noteAction": mr.get("action"),
            })
            continue
        # First matching firewall rule takes precedence
        first = hits[0]
        if first.get("action") == mr.get("action"):
            matches.append({
                "srcVlan": mr.get("srcVlan"),
                "dstVlan": mr.get("dstVlan"),
                "action": mr.get("action"),
                "device": first.get("device") or first.get("source"),
            })
        else:
            mismatches.append({
                "srcVlan": mr.get("srcVlan"),
                "dstVlan": mr.get("dstVlan"),
                "noteAction": mr.get("action"),
                "liveAction": first.get("action"),
                "livePorts": first.get("ports") or "",
                "device": first.get("device") or first.get("source"),
            })

    undocumented_live: list[dict[str, Any]] = []
    seen_undoc: set[tuple[str, str]] = set()
    for lr in live_rules or []:
        pair = (_zone_key(lr.get("srcVlan")), _zone_key(lr.get("dstVlan")))
        if pair not in manual_pairs and pair not in seen_undoc:
            seen_undoc.add(pair)
            undocumented_live.append({
                "srcVlan": lr.get("srcVlan"),
                "dstVlan": lr.get("dstVlan"),
                "liveAction": lr.get("action"),
                "livePorts": lr.get("ports") or "",
                "device": lr.get("device") or lr.get("source"),
            })

    return {
        "matches": matches,
        "mismatches": mismatches,
        "missingLive": missing_live,
        "undocumentedLive": undocumented_live[:100],
        "summary": {
            "matches": len(matches),
            "mismatches": len(mismatches),
            "missingLive": len(missing_live),
            "undocumentedLive": len(undocumented_live),
        },
    }


def _configured_firewalls(settings: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not isinstance(settings, dict):
        return []
    try:
        import z9_network_devices as _nd
        all_devs = _nd.devices(settings)
    except Exception:
        all_devs = []
    return [d for d in all_devs if d.get("type") in SUPPORTED_FW_TYPES and d.get("host")]


def sync_fw_matrix_from_firewalls(
    data_dir: Path,
    topology_path: Path,
    settings: dict[str, Any] | None = None,
    *,
    device_id: str = "",
    fetch_fn: Callable[..., Any] | None = None,
    unifi_cls: Any = None,
) -> dict[str, Any]:
    """Read live rules from configured OPNsense, pfSense, UniFi, and MikroTik devices and compare with notes."""
    devs = _configured_firewalls(settings)
    if device_id:
        devs = [d for d in devs if d.get("id") == device_id]
    else:
        devs = [d for d in devs if d.get("enabled", True)]

    if not devs:
        return {
            "ok": False,
            "error_key": "fwMatrixNoDevices",
            "error": "No enabled OPNsense, pfSense, UniFi, or MikroTik RouterOS devices are configured in Settings → Hardware.",
        }

    old = _read_json(_fw_live_file(data_dir), {})
    old_rules = [r for r in (old.get("liveRules") if isinstance(old, dict) else None) or [] if isinstance(r, dict)]
    live_rules: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []
    for dev in devs:
        dtype = str(dev.get("type") or "")
        dname = str(dev.get("name") or dev.get("host") or dtype)
        try:
            if dtype == "opnsense":
                rows = _read_opnsense_rules(dev, fetch_fn=fetch_fn)
            elif dtype == "pfsense":
                rows = _read_pfsense_rules(dev, fetch_fn=fetch_fn)
            elif dtype == "unifi":
                rows = _read_unifi_rules(dev, unifi_cls=unifi_cls)
            elif dtype == "routeros":
                rows = _read_routeros_rules(dev, fetch_fn=fetch_fn)
            else:
                continue
            live_rules.extend(rows)
            sources.append({"id": dev.get("id"), "name": dname, "type": dtype, "ok": True, "count": len(rows)})
        except Exception as exc:
            sources.append({"id": dev.get("id"), "name": dname, "type": dtype, "ok": False, "count": 0, "error": str(exc)[:200]})
            live_rules.extend(r for r in old_rules if r.get("device") == dname)  # no answer does not mean no rules

    synced_at = exact_now_iso()
    snap = {"syncedAt": synced_at, "sources": sources, "liveRules": live_rules[:500]}
    _write_json(_fw_live_file(data_dir), snap)
    res = get_fw_matrix(data_dir, topology_path, settings=settings)
    res["ok"] = any(s.get("ok") for s in sources)
    if not res["ok"]:
        res["error"] = "; ".join(f"{s['name']}: {s.get('error') or 'failed'}" for s in sources)
    return res


def _discover_vlans(topology_path: Path, rules: List[Dict[str, Any]], live_rules: List[Dict[str, Any]] | None = None) -> List[str]:
    vlans = set()
    for n in load_nodes(topology_path):
        v = str(n.get("vlan") or "").strip()
        if v:
            vlans.add(v if v.upper().startswith("VLAN") else f"VLAN {v}")
    for r in list(rules) + list(live_rules or []):
        for k in ("srcVlan", "dstVlan"):
            v = str(r.get(k) or "").strip()
            if v and v.upper() != "ANY":
                vlans.add(v)
    return sorted(vlans)


def get_fw_matrix(data_dir: Path, topology_path: Path, settings: dict[str, Any] | None = None) -> Dict[str, Any]:
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    live_snap = _read_json(_fw_live_file(data_dir), {})
    if not isinstance(live_snap, dict):
        live_snap = {}
    live_rules = live_snap.get("liveRules") if isinstance(live_snap.get("liveRules"), list) else []
    live_sources = live_snap.get("sources") if isinstance(live_snap.get("sources"), list) else []
    vlans = _discover_vlans(topology_path, rules, live_rules)
    warnings = []
    for r in rules:
        src = str(r.get("srcVlan") or "").upper()
        dst = str(r.get("dstVlan") or "").upper()
        act = str(r.get("action") or "").lower()
        ports = str(r.get("ports") or "ANY").upper()
        if act == "allow" and (src == "ANY" or dst == "ANY") and ports in ("", "ANY", "*"):
            warnings.append({"src": r.get("srcVlan"), "dst": r.get("dstVlan")})
        elif act == "allow" and "GUEST" in src and ("LAN" in dst or "SERVER" in dst or "MGMT" in dst):
            warnings.append({"src": r.get("srcVlan"), "dst": r.get("dstVlan")})
    configured = [
        {"id": d.get("id"), "name": d.get("name") or d.get("host"), "type": d.get("type"), "enabled": bool(d.get("enabled", True))}
        for d in _configured_firewalls(settings)
    ]
    comparison = compare_fw_matrix(rules, live_rules) if (live_rules or live_sources) else None
    return {
        "ok": True,
        "vlans": vlans,
        "rules": rules,
        "warnings": warnings,
        "liveRules": live_rules,
        "liveSources": live_sources,
        "liveSyncedAt": str(live_snap.get("syncedAt") or ""),
        "comparison": comparison,
        "configuredFirewalls": configured,
    }


def save_fw_rule(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    src = str(payload.get("srcVlan") or "").strip()
    dst = str(payload.get("dstVlan") or "").strip()
    if not src or not dst:
        return {"ok": False, "error_key": "errFillFields", "error": "Source VLAN and Destination VLAN are required"}
    action = str(payload.get("action") or "allow").strip().lower()
    if action not in ("allow", "limited", "block"):
        action = "allow"
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    rid = str(payload.get("id") or "").strip() or f"fw-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": rid,
        "srcVlan": src[:48],
        "dstVlan": dst[:48],
        "action": action,
        "ports": str(payload.get("ports") or ("ANY" if action == "allow" else "")).strip()[:80],
        "source": str(payload.get("source") or "manual").strip()[:32],
        "note": str(payload.get("note") or "").strip()[:140],
    }
    rules = [r for r in rules if r.get("id") != rid]
    rules.append(entry)
    _write_json(_fw_file(data_dir), rules)
    return {"ok": True, "rule": entry}


def delete_fw_rule(data_dir: Path, rule_id: str) -> Dict[str, Any]:
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    before = len(rules)
    rules = [r for r in rules if r.get("id") != rule_id]
    _write_json(_fw_file(data_dir), rules)
    return {"ok": True, "deleted": before - len(rules)}


def _req_settings(req: Any) -> dict[str, Any]:
    try:
        return req.settings() if callable(getattr(req, "settings", None)) else {}
    except Exception:
        return {}


def route_v45_fw_get(req: Any) -> None:
    req.send(200, get_fw_matrix(req.data_dir, req.topology_path(), settings=_req_settings(req)))


def route_v45_fw_save(req: Any) -> None:
    req.send(200, save_fw_rule(req.data_dir, req.body()))


def route_v45_fw_delete(req: Any) -> None:
    req.send(200, delete_fw_rule(req.data_dir, str(req.body().get("id") or "")))


def route_v45_fw_sync(req: Any) -> None:
    body = req.body()
    res = sync_fw_matrix_from_firewalls(
        req.data_dir,
        req.topology_path(),
        settings=_req_settings(req),
        device_id=str(body.get("deviceId") or "").strip(),
    )
    req.send(200 if res.get("ok") else 400, res)


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/v45/fw-matrix", route_v45_fw_get, "audit"),
    ("POST", "/api/v45/fw-matrix", route_v45_fw_save, "audit"),
    ("POST", "/api/v45/fw-matrix/delete", route_v45_fw_delete, "audit"),
    ("POST", "/api/v45/fw-matrix/sync", route_v45_fw_sync, "audit"),
]
