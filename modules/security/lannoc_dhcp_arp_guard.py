"""DHCP and ARP guard: full address pools, unknown DHCP servers, and a gateway that changed its MAC address."""
from __future__ import annotations

import ipaddress
import re
import threading
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, node_ips, now_iso as _now_iso, number_between, read_json as _read_json, write_json as _write_json

_LOCK = threading.Lock()


def _dhcp_arp_path(data_dir: Path) -> Path:
    return data_dir / "dhcp_arp_guard.json"


def _mac(raw: Any) -> str:
    """AA:BB:CC:DD:EE:FF from any way of writing it, "" when it is no MAC address."""
    h = re.sub(r"[^0-9A-F]", "", str(raw or "").upper())
    return ":".join(h[i:i + 2] for i in range(0, 12, 2)) if len(h) == 12 else ""


def get_dhcp_arp_config(data_dir: Path) -> dict[str, Any]:
    cfg = _read_json(_dhcp_arp_path(data_dir), {
        "authorized_dhcp_servers": [],
        "gateway_mac_baseline": {},
        "pools": [],
        "exhaustion_threshold_pct": 85,
    })
    return cfg if isinstance(cfg, dict) else {}


def _network(raw: Any) -> ipaddress.IPv4Network:
    try:
        return ipaddress.IPv4Network(str(raw or "").strip(), strict=False)
    except ValueError:
        raise KeyedError("ipamErrCidr", f"{str(raw)[:60]} is not a network such as 192.168.10.0/24.", {"cidr": str(raw)[:60]}) from None


def _address(raw: Any) -> str:
    try:
        return str(ipaddress.ip_address(str(raw or "").strip()))
    except ValueError:
        raise KeyedError("v63ErrAddress", f"{str(raw)[:60]} is not an IP address.", {"ip": str(raw)[:60]}) from None


def save_dhcp_arp_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cur = get_dhcp_arp_config(data_dir)
        if "authorized_dhcp_servers" in payload and isinstance(payload["authorized_dhcp_servers"], list):
            cur["authorized_dhcp_servers"] = [_address(x) for x in payload["authorized_dhcp_servers"][:64] if str(x or "").strip()]
        if "pools" in payload and isinstance(payload["pools"], list):
            clean_pools = []
            for p in payload["pools"][:64]:
                if not isinstance(p, dict):
                    continue
                net = _network(p.get("cidr"))
                hosts = max(1, net.num_addresses - 2)
                clean_pools.append({
                    "name": str(p.get("name") or net).strip()[:80],
                    "cidr": str(net),
                    "pool_size": int(number_between("pool_size", p.get("pool_size") or hosts, 1, hosts)),
                    "vlan": str(p.get("vlan") or "").strip(),
                })
            cur["pools"] = clean_pools
        if "exhaustion_threshold_pct" in payload:
            cur["exhaustion_threshold_pct"] = int(number_between("exhaustion_threshold_pct", payload["exhaustion_threshold_pct"], 50, 99))
        if isinstance(payload.get("accept_gateway_macs"), dict):  # a router that was replaced: this address is the right one now
            cur["gateway_mac_baseline"] = {**(cur.get("gateway_mac_baseline") or {}),
                                           **{str(ip).strip(): m for ip, v in payload["accept_gateway_macs"].items() if (m := _mac(v))}}
        _write_json(_dhcp_arp_path(data_dir), cur)
    return {"ok": True, "config": cur}


def evaluate_dhcp_and_arp_guard(
    data_dir: Path,
    topology: dict[str, Any],
    observed_dhcp_servers: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate DHCP pool utilization (>threshold%), rogue DHCP servers, and gateway MAC changes (ARP spoofing)."""
    nodes = [n for n in (topology.get("nodes") or []) if isinstance(n, dict)] if isinstance(topology, dict) else []
    # Every address once: a device can have several, and two entries can share one.
    addresses = set()
    for ip_s in (ip for n in nodes for ip in node_ips(n)):
        try:
            addresses.add(ipaddress.IPv4Address(ip_s))
        except ValueError:
            pass
    with _LOCK:
        cfg = get_dhcp_arp_config(data_dir)
        thresh = int(cfg.get("exhaustion_threshold_pct") or 85)
        auth_dhcp = set(cfg.get("authorized_dhcp_servers") or [])
        gw_base = dict(cfg.get("gateway_mac_baseline") or {})
        pools = list(cfg.get("pools") or [])

        # Nothing entered: the /24 networks of the private addresses on the map
        from_map = not pools
        if from_map:
            nets = {ipaddress.IPv4Network(f"{ip}/24", strict=False) for ip in addresses if ip.is_private and not ip.is_link_local and not ip.is_loopback}
            pools = [{"name": str(k), "cidr": str(k), "pool_size": 254, "vlan": ""} for k in sorted(nets)]

        pool_reports = []
        alerts: list[dict[str, Any]] = []
        for pool in pools:
            try:
                net_obj = ipaddress.ip_network(pool["cidr"], strict=False)
            except Exception:
                continue
            used = sum(1 for ip in addresses if ip in net_obj)
            cap = max(1, int(pool.get("pool_size") or 254))
            pct = round((used / cap) * 100.0, 1)
            exhausted = pct >= thresh
            if exhausted:
                alerts.append({
                    "type": "dhcp_exhaustion",
                    "severity": "critical" if pct >= 95 else "warn",
                    "detail": f"DHCP pool {pool['name']} ({pool['cidr']}) is {pct}% full ({used}/{cap})",
                    "detail_key": "netDhcpPoolFull",
                    "detail_params": {"name": pool["name"], "pct": pct, "used": used, "size": cap},
                    "ts": _now_iso(),
                })
            pool_reports.append({**pool, "used": used, "utilization_pct": pct, "exhausted": exhausted})

        # Rogue DHCP check
        for srv_ip in (observed_dhcp_servers or []):
            s_ip = str(srv_ip or "").strip()
            if s_ip and auth_dhcp and s_ip not in auth_dhcp:
                alerts.append({
                    "type": "rogue_dhcp",
                    "severity": "critical",
                    "detail": f"Rogue DHCP server detected at {s_ip} (not in authorized list)",
                    "detail_key": "netDhcpRogue",
                    "detail_params": {"ip": s_ip},
                    "ts": _now_iso(),
                })

        # Gateway MAC change / ARP spoofing detection
        for n in nodes:
            cat = str(n.get("category") or n.get("type") or "").lower()
            is_gw = cat in ("router", "gateway", "firewall", "modem") or bool(n.get("isGateway"))
            if not is_gw:
                continue
            ip_s = next(iter(node_ips(n)), "")
            macs = [m for m in map(_mac, [n.get("mac"), *(n["macs"] if isinstance(n.get("macs"), list) else [])]) if m]
            if not ip_s or not macs:
                continue
            mac_s = macs[0]
            prev_mac = _mac(gw_base.get(ip_s))
            if prev_mac and prev_mac not in macs:
                alerts.append({
                    "type": "arp_spoof_gateway",
                    "severity": "critical",
                    "detail": f"Gateway {ip_s} changed its MAC address from {prev_mac} to {mac_s}: ARP spoofing, or a replaced router.",
                    "detail_key": "netGwMacChanged",
                    "detail_params": {"ip": ip_s, "old": prev_mac, "new": mac_s},
                    "ts": _now_iso(),
                })
            elif not prev_mac:
                gw_base[ip_s] = mac_s

        if gw_base != (cfg.get("gateway_mac_baseline") or {}):  # only a new gateway: opening the card writes nothing
            _write_json(_dhcp_arp_path(data_dir), {**cfg, "gateway_mac_baseline": gw_base})

    return {
        "ok": True,
        "checked_at": _now_iso(),
        "threshold_pct": thresh,
        "from_map": from_map,
        "pools": pool_reports,
        "gateway_mac_baseline": gw_base,
        "alerts": alerts,
        "alert_count": len(alerts),
    }


# --- routes --------------------------------------------------------------------------------------------------------

def _route_state(req: Any) -> None:
    req.send(200, evaluate_dhcp_and_arp_guard(req.data_dir, req.topology()))


def _route_config(req: Any) -> None:
    req.send_result(save_dhcp_arp_config(req.data_dir, req.body()))


def _route_evaluate(req: Any) -> None:
    seen = req.body(allow_empty=True).get("observed_dhcp_servers")
    req.send_result(evaluate_dhcp_and_arp_guard(req.data_dir, req.topology(), observed_dhcp_servers=seen if isinstance(seen, list) else None))


ROUTES = [
    ("GET", "/api/v59/dhcp-arp",          _route_state, "audit"),
    ("POST", "/api/v59/dhcp-arp/config",   _route_config, "audit"),
    ("POST", "/api/v59/dhcp-arp/evaluate", _route_evaluate, "audit"),
]
