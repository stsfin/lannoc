"""DHCP and ARP guard: full address pools, unknown DHCP servers, and a gateway that changed its MAC address."""
from __future__ import annotations

import ipaddress
import re
import threading
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json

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
        "alerts": [],
    })
    return cfg if isinstance(cfg, dict) else {}


def save_dhcp_arp_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cur = get_dhcp_arp_config(data_dir)
        if "authorized_dhcp_servers" in payload and isinstance(payload["authorized_dhcp_servers"], list):
            cur["authorized_dhcp_servers"] = [str(x).strip() for x in payload["authorized_dhcp_servers"] if str(x).strip()]
        if "pools" in payload and isinstance(payload["pools"], list):
            clean_pools = []
            for p in payload["pools"][:64]:
                if not isinstance(p, dict):
                    continue
                cidr = str(p.get("cidr") or "").strip()
                if not cidr:
                    continue
                clean_pools.append({
                    "name": str(p.get("name") or cidr).strip(),
                    "cidr": cidr,
                    "pool_size": max(1, int(p.get("pool_size") or 254)),
                    "vlan": str(p.get("vlan") or "").strip(),
                })
            cur["pools"] = clean_pools
        if "exhaustion_threshold_pct" in payload:
            cur["exhaustion_threshold_pct"] = max(50, min(99, int(payload["exhaustion_threshold_pct"] or 85)))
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
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    with _LOCK:
        cfg = get_dhcp_arp_config(data_dir)
        thresh = int(cfg.get("exhaustion_threshold_pct") or 85)
        auth_dhcp = set(cfg.get("authorized_dhcp_servers") or [])
        gw_base = dict(cfg.get("gateway_mac_baseline") or {})
        pools = list(cfg.get("pools") or [])

        # Auto-infer /24 pools from topology IPs if none explicitly configured
        if not pools:
            nets: dict[str, int] = {}
            for n in nodes:
                if not isinstance(n, dict):
                    continue
                ip_s = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "").strip()
                try:
                    net = str(ipaddress.ip_network(f"{ip_s}/24", strict=False))
                    nets[net] = nets.get(net, 0) + 1
                except Exception:
                    pass
            pools = [{"name": k, "cidr": k, "pool_size": 254, "vlan": ""} for k in sorted(nets.keys())]

        pool_reports = []
        alerts: list[dict[str, Any]] = []
        for pool in pools:
            try:
                net_obj = ipaddress.ip_network(pool["cidr"], strict=False)
            except Exception:
                continue
            used = 0
            for n in nodes:
                if not isinstance(n, dict):
                    continue
                ip_s = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "").strip()
                try:
                    if ipaddress.ip_address(ip_s) in net_obj:
                        used += 1
                except Exception:
                    pass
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
            if not isinstance(n, dict):
                continue
            cat = str(n.get("category") or n.get("type") or "").lower()
            is_gw = cat in ("router", "gateway", "firewall", "modem") or bool(n.get("isGateway"))
            if not is_gw:
                continue
            ip_s = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "").strip()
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

        cfg["gateway_mac_baseline"] = gw_base
        cfg["alerts"] = alerts[-100:]
        cfg["last_checked_at"] = _now_iso()
        _write_json(_dhcp_arp_path(data_dir), cfg)

    return {
        "ok": True,
        "checked_at": cfg["last_checked_at"],
        "threshold_pct": thresh,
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
