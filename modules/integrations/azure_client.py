"""
Z9 Control Center — Microsoft Azure Hybrid Cloud & Network Integration

Zero-dependency Azure Resource Manager (ARM) REST API client using OAuth2
Client Credentials (Service Principal with Reader role on Subscription):
  - Virtual Networks (VNets), Subnets, Peerings + local LAN CIDR overlap warnings
  - Site-to-Site VPN & ExpressRoute Connections (status, BGP, ingress/egress bytes)
  - Azure Virtual Machines (size, OS, region, private/public IPs, Portal deep-link)
  - Azure Arc-Enabled Hybrid Servers (on-prem machines connected to Azure)
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from lannoc_common import KeyedError, Remembered, open_url, service_refused
from lannoc_router import error_answer

_TOKEN_CACHE: dict[tuple[str, str, str], tuple[str, float]] = {}
_overview = Remembered(60)

ARM_BASE = "https://management.azure.com"
PORTAL_BASE = "https://portal.azure.com/#@"


def _http_json(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: int = 12,
) -> dict[str, Any]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with open_url(req, timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            err_body = e.read().decode("utf-8", errors="replace")
            j = json.loads(err_body)
            detail = (
                j.get("error_description")
                or (j.get("error", {}).get("message") if isinstance(j.get("error"), dict) else j.get("error"))
                or err_body[:220]
            )
        except Exception:
            detail = str(e.reason)
        raise service_refused("Azure", e.code, detail) from e


def _get_access_token(tenant_id: str, client_id: str, client_secret: str, fresh: bool = False) -> str:
    tid = (tenant_id or "").strip()
    cid = (client_id or "").strip()
    csec = (client_secret or "").strip()
    if not tid or not cid or not csec:
        raise KeyedError("azureErrSetup", "Enter the tenant ID, the client ID and the client secret.")

    cache_key = (tid, cid, hashlib.sha256(csec.encode("utf-8")).hexdigest())
    cached = _TOKEN_CACHE.get(cache_key)
    now = time.time()
    if cached and cached[1] > now + 60 and not fresh:
        return cached[0]

    token_url = f"https://login.microsoftonline.com/{urllib.parse.quote(tid, safe='')}/oauth2/v2.0/token"
    form = urllib.parse.urlencode(
        {
            "grant_type": "client_credentials",
            "client_id": cid,
            "client_secret": csec,
            "scope": "https://management.azure.com/.default",
        }
    ).encode("utf-8")
    data = _http_json(
        token_url,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
        body=form,
        timeout=12,
    )
    tok = data.get("access_token")
    if not tok:
        raise RuntimeError("Azure OAuth2 did not return an access_token")
    expires_in = int(data.get("expires_in") or 3599)
    _TOKEN_CACHE[cache_key] = (tok, now + max(120, expires_in))
    return tok


def _arm_get(token: str, path: str) -> dict[str, Any]:
    if path.startswith("https://"):
        parsed = urllib.parse.urlparse(path)
        if parsed.hostname != "management.azure.com":
            raise ValueError(f"Refusing untrusted Azure ARM nextLink host: {parsed.hostname}")
        url = path
    else:
        url = f"{ARM_BASE}{path}"
    return _http_json(
        url,
        method="GET",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        timeout=14,
    )


def _arm_list_all(token: str, path: str, max_pages: int = 50) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    next_url: str | None = path
    pages = 0
    while next_url and pages < max_pages:
        data = _arm_get(token, next_url)
        vals = data.get("value")
        if isinstance(vals, list):
            items.extend(vals)
        next_url = data.get("nextLink")
        pages += 1
    return items


def _rg_from_id(res_id: str) -> str:
    parts = (res_id or "").split("/")
    for i, part in enumerate(parts):
        if part.lower() == "resourcegroups" and i + 1 < len(parts):
            return parts[i + 1]
    return ""


def _portal_link(tenant_id: str, res_id: str) -> str:
    if not res_id:
        return "https://portal.azure.com/"
    tid = (tenant_id or "").strip()
    if tid:
        return f"{PORTAL_BASE}{urllib.parse.quote(tid, safe='')}/resource{res_id}/overview"
    return f"https://portal.azure.com/#resource{res_id}/overview"


def _check_cidr_overlaps(prefixes: list[str], local_nets: list[ipaddress.IPv4Network]) -> list[str]:
    overlaps: list[str] = []
    for p in prefixes:
        try:
            net = ipaddress.ip_network(p, strict=False)
            if not isinstance(net, ipaddress.IPv4Network):
                continue
            for ln in local_nets:
                if net.overlaps(ln):
                    overlaps.append(f"{p} ↔ {ln}")
        except Exception:
            continue
    return overlaps


def get_azure_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    az = (saved or {}).get("azure") or {}
    return {
        "enabled": bool(az.get("enabled", False)),
        "tenantId": str(az.get("tenantId") or ""),
        "clientId": str(az.get("clientId") or ""),
        "hasSecret": bool(az.get("clientSecret")),
        "subscriptionId": str(az.get("subscriptionId") or ""),
    }


def save_azure_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    az = dict((saved or {}).get("azure") or {})
    if "enabled" in body:
        az["enabled"] = bool(body.get("enabled"))
    if "tenantId" in body:
        az["tenantId"] = str(body.get("tenantId") or "").strip()
    if "clientId" in body:
        az["clientId"] = str(body.get("clientId") or "").strip()
    if "subscriptionId" in body:
        az["subscriptionId"] = str(body.get("subscriptionId") or "").strip()
    if body.get("clientSecret"):
        az["clientSecret"] = str(body.get("clientSecret")).strip()
    elif body.get("clearSecret"):
        az["clientSecret"] = ""
    saved["azure"] = az
    return get_azure_public_config(saved)


def _resolve_subscription(token: str, configured_sub: str) -> tuple[str, str, list[dict[str, str]]]:
    subs_raw = _arm_list_all(token, "/subscriptions?api-version=2022-12-01")
    subs = [
        {
            "id": str(s.get("subscriptionId") or ""),
            "name": str(s.get("displayName") or s.get("subscriptionId") or ""),
            "state": str(s.get("state") or ""),
        }
        for s in subs_raw
        if s.get("subscriptionId")
    ]
    sub_id = (configured_sub or "").strip()
    sub_name = sub_id
    if sub_id:
        for s in subs:
            if s["id"].lower() == sub_id.lower():
                sub_name = s["name"]
                break
        return sub_id, sub_name, subs
    for s in subs:
        if s["state"].lower() == "enabled":
            return s["id"], s["name"], subs
    if subs:
        return subs[0]["id"], subs[0]["name"], subs
    raise KeyedError("azureErrNoSub", "This app sees no subscription. Give it the Reader role on the subscription.")


def test_azure_connection(cfg: dict[str, Any]) -> dict[str, Any]:
    tid = str(cfg.get("tenantId") or "").strip()
    cid = str(cfg.get("clientId") or "").strip()
    csec = str(cfg.get("clientSecret") or "").strip()
    sub_cfg = str(cfg.get("subscriptionId") or "").strip()
    token = _get_access_token(tid, cid, csec, fresh=True)  # a remembered one would pass with a wrong secret
    sub_id, sub_name, subs = _resolve_subscription(token, sub_cfg)
    _arm_list_all(token, f"/subscriptions/{sub_id}/resources?api-version=2021-04-01&$top=1", max_pages=1)  # Reader role there?
    return {
        "ok": True,
        "tenantId": tid,
        "subscriptionId": sub_id,
        "subscriptionName": sub_name,
        "subscriptions": subs[:20],
    }


def fetch_azure_overview(
    cfg: dict[str, Any],
    local_cidrs: list[str] | None = None,
) -> dict[str, Any]:
    if not cfg.get("enabled"):
        return {"enabled": False, "configured": False}
    tid = str(cfg.get("tenantId") or "").strip()
    cid = str(cfg.get("clientId") or "").strip()
    csec = str(cfg.get("clientSecret") or "").strip()
    if not tid or not cid or not csec:
        return {"enabled": True, "configured": False}

    token = _get_access_token(tid, cid, csec)
    sub_id, sub_name, subs = _resolve_subscription(token, str(cfg.get("subscriptionId") or ""))

    local_nets: list[ipaddress.IPv4Network] = []
    for c in (local_cidrs or []):
        try:
            n = ipaddress.ip_network(str(c).strip(), strict=False)
            if isinstance(n, ipaddress.IPv4Network):
                local_nets.append(n)
        except Exception:
            pass

    errors: list[dict[str, str]] = []  # what could not be read, shown on the card with the part's own name

    def failed(part: str, exc: Exception) -> None:
        errors.append({**error_answer(exc, f"azure {part}"), "part": part})

    # 1. Virtual Networks
    vnets: list[dict[str, Any]] = []
    try:
        raw_vnets = _arm_list_all(
            token,
            f"/subscriptions/{sub_id}/providers/Microsoft.Network/virtualNetworks?api-version=2023-11-01",
        )
        for v in raw_vnets:
            props = v.get("properties") or {}
            prefixes = list((props.get("addressSpace") or {}).get("addressPrefixes") or [])
            subnets = []
            for sn in (props.get("subnets") or []):
                sprops = sn.get("properties") or {}
                sprefix = sprops.get("addressPrefix") or ", ".join(sprops.get("addressPrefixes") or [])
                subnets.append({"name": sn.get("name") or "", "prefix": sprefix})
            peerings = [
                {
                    "name": pr.get("name") or "",
                    "state": (pr.get("properties") or {}).get("peeringState") or "Unknown",
                }
                for pr in (props.get("virtualNetworkPeerings") or [])
            ]
            overlaps = _check_cidr_overlaps(prefixes, local_nets)
            vnets.append(
                {
                    "id": v.get("id") or "",
                    "name": v.get("name") or "",
                    "location": v.get("location") or "",
                    "resourceGroup": _rg_from_id(v.get("id") or ""),
                    "prefixes": prefixes,
                    "subnets": subnets,
                    "peerings": peerings,
                    "overlaps": overlaps,
                    "portalUrl": _portal_link(tid, v.get("id") or ""),
                }
            )
    except Exception as e:
        failed("vnets", e)

    # 2. VPN / ExpressRoute Connections
    connections: list[dict[str, Any]] = []
    try:
        # Azure lists connections only per resource group, and that list has no status: find them, then ask for each.
        found = _arm_list_all(token, f"/subscriptions/{sub_id}/resources?api-version=2021-04-01&$filter="
                              + urllib.parse.quote("resourceType eq 'Microsoft.Network/connections'"))
        with ThreadPoolExecutor(max_workers=6) as pool:
            raw_conns = list(pool.map(lambda c: _arm_get(token, f"{c['id']}?api-version=2023-11-01"), found))
        for c in raw_conns:
            props = c.get("properties") or {}
            connections.append(
                {
                    "id": c.get("id") or "",
                    "name": c.get("name") or "",
                    "location": c.get("location") or "",
                    "resourceGroup": _rg_from_id(c.get("id") or ""),
                    "type": props.get("connectionType") or "IPsec",
                    "status": props.get("connectionStatus") or "Unknown",
                    "enableBgp": bool(props.get("enableBgp")),
                    "ingressBytes": int(props.get("ingressBytesTransferred") or 0),
                    "egressBytes": int(props.get("egressBytesTransferred") or 0),
                    "portalUrl": _portal_link(tid, c.get("id") or ""),
                }
            )
    except Exception as e:
        failed("connections", e)

    # 3. NIC & Public IP lookup maps (best effort for VM private/public IPs)
    nic_ip_map: dict[str, dict[str, str]] = {}
    pip_map: dict[str, str] = {}
    try:
        raw_pips = _arm_list_all(
            token,
            f"/subscriptions/{sub_id}/providers/Microsoft.Network/publicIPAddresses?api-version=2023-11-01",
        )
        for p in raw_pips:
            pid = (p.get("id") or "").lower()
            ip = (p.get("properties") or {}).get("ipAddress") or ""
            if pid and ip:
                pip_map[pid] = ip
    except Exception as e:
        failed("addresses", e)

    try:
        raw_nics = _arm_list_all(
            token,
            f"/subscriptions/{sub_id}/providers/Microsoft.Network/networkInterfaces?api-version=2023-11-01",
        )
        for nic in raw_nics:
            nid = (nic.get("id") or "").lower()
            cfgs = (nic.get("properties") or {}).get("ipConfigurations") or []
            priv = ""
            pub = ""
            for cfg_i in cfgs:
                ip_p = cfg_i.get("properties") or {}
                if not priv and ip_p.get("privateIPAddress"):
                    priv = ip_p["privateIPAddress"]
                pub_ref = ((ip_p.get("publicIPAddress") or {}).get("id") or "").lower()
                if not pub and pub_ref and pub_ref in pip_map:
                    pub = pip_map[pub_ref]
            if nid:
                nic_ip_map[nid] = {"privateIp": priv, "publicIp": pub}
    except Exception as e:
        failed("addresses", e)

    # 4. Virtual Machines
    vms: list[dict[str, Any]] = []
    try:
        # One list has the size and the network, the other (statusOnly) has the power state.
        path = f"/subscriptions/{sub_id}/providers/Microsoft.Compute/virtualMachines?api-version=2024-03-01"
        raw_vms = _arm_list_all(token, path)
        states = {str(v.get("id") or "").lower(): (v.get("properties") or {}).get("instanceView") or {}
                  for v in (_arm_list_all(token, path + "&statusOnly=true") if raw_vms else [])}
        for vm in raw_vms:
            props = vm.get("properties") or {}
            hw = props.get("hardwareProfile") or {}
            os_type = ((props.get("storageProfile") or {}).get("osDisk") or {}).get("osType") or ""
            power = "Unknown"
            for st in states.get(str(vm.get("id") or "").lower(), {}).get("statuses") or []:
                code = str(st.get("code") or "")
                if code.startswith("PowerState/"):
                    power = st.get("displayStatus") or code.split("/", 1)[1]
                    break
            priv_ip = ""
            pub_ip = ""
            for nref in ((props.get("networkProfile") or {}).get("networkInterfaces") or []):
                nid = (nref.get("id") or "").lower()
                if nid in nic_ip_map:
                    priv_ip = priv_ip or nic_ip_map[nid].get("privateIp", "")
                    pub_ip = pub_ip or nic_ip_map[nid].get("publicIp", "")
            vms.append(
                {
                    "id": vm.get("id") or "",
                    "name": vm.get("name") or "",
                    "location": vm.get("location") or "",
                    "resourceGroup": _rg_from_id(vm.get("id") or ""),
                    "size": hw.get("vmSize") or "",
                    "os": os_type,
                    "powerState": power,
                    "running": "running" in power.lower(),
                    "privateIp": priv_ip,
                    "publicIp": pub_ip,
                    "portalUrl": _portal_link(tid, vm.get("id") or ""),
                }
            )
    except Exception as e:
        failed("vms", e)

    # 5. Azure Arc-Enabled Hybrid Servers
    arc_machines: list[dict[str, Any]] = []
    try:
        raw_arc = _arm_list_all(
            token,
            f"/subscriptions/{sub_id}/providers/Microsoft.HybridCompute/machines?api-version=2023-10-03-preview",
        )
        for m in raw_arc:
            props = m.get("properties") or {}
            status = props.get("status") or "Unknown"
            arc_machines.append(
                {
                    "id": m.get("id") or "",
                    "name": m.get("name") or "",
                    "location": m.get("location") or "",
                    "resourceGroup": _rg_from_id(m.get("id") or ""),
                    "status": status,
                    "connected": status.lower() == "connected",
                    "os": f"{props.get('osName') or ''} {props.get('osVersion') or ''}".strip(),
                    "agentVersion": props.get("agentVersion") or "",
                    "portalUrl": _portal_link(tid, m.get("id") or ""),
                }
            )
    except Exception as e:
        if "regist" not in str(e).lower():  # a subscription that never used Arc has nothing to list
            failed("arcMachines", e)

    overlap_count = sum(len(v["overlaps"]) for v in vnets)
    return {
        "enabled": True,
        "configured": True,
        "tenantId": tid,
        "subscriptionId": sub_id,
        "subscriptionName": sub_name,
        "subscriptions": subs[:20],
        "vnets": vnets,
        "connections": connections,
        "vms": vms,
        "arcMachines": arc_machines,
        "summary": {
            "vnets": len(vnets),
            "connections": len(connections),
            "connectionsUp": sum(1 for c in connections if str(c["status"]).lower() == "connected"),
            "vms": len(vms),
            "vmsRunning": sum(1 for v in vms if v["running"]),
            "arcMachines": len(arc_machines),
            "arcConnected": sum(1 for m in arc_machines if m["connected"]),
            "overlapWarnings": overlap_count,
        },
        "errors": errors,
        "fetchedAt": int(time.time()),
    }


# ── Routes (/api/v31/azure: overview, settings, test) ──


def _local_cidrs(req: Any) -> list[str]:
    """The map's own subnets, so cloud networks that overlap them can be flagged."""
    local_cidrs: list[str] = []
    try:
        topo = req.topology()
        s_meta = (topo.get("meta") or {}).get("subnet")
        if s_meta:
            local_cidrs.append(str(s_meta))
        for net in (topo.get("networks") or []):
            if isinstance(net, dict) and net.get("cidr"):
                local_cidrs.append(str(net["cidr"]))
    except Exception:
        pass
    return local_cidrs


def _route_azure_overview(req: Any) -> None:
    try:
        saved = req.settings()
        cfg, cidrs = saved.get("azure") or {}, _local_cidrs(req)
        req.send(200, _overview.get((cfg, cidrs), lambda: {"ok": True, **fetch_azure_overview(cfg, local_cidrs=cidrs)}, req.query("fresh") == "1"))
    except Exception as exc:
        req.send(200, {"enabled": True, "configured": True, **error_answer(exc, "azure")})


def _route_azure_config_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_azure_public_config(req.settings())})


def _route_azure_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_azure_config(cur, body))})


def _route_azure_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    saved_az = dict(req.settings().get("azure") or {})
    merged = {
        "tenantId": str(body.get("tenantId") or saved_az.get("tenantId") or "").strip(),
        "clientId": str(body.get("clientId") or saved_az.get("clientId") or "").strip(),
        "clientSecret": str(body.get("clientSecret") or saved_az.get("clientSecret") or "").strip(),
        "subscriptionId": str(body.get("subscriptionId") or saved_az.get("subscriptionId") or "").strip(),
    }
    req.send(200, test_azure_connection(merged))


ROUTES = [
    ("GET",  "/api/v31/azure",         _route_azure_overview,     None),
    ("GET",  "/api/v31/azure/config",  _route_azure_config_get,   None),
    ("POST", "/api/v31/azure/config",  _route_azure_config_post,  None),
    ("POST", "/api/v31/azure/test",    _route_azure_test,         None),
]
