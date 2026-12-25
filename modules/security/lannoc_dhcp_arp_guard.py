"""DHCP and ARP guard: full address pools, unknown DHCP servers, and a gateway that changed its MAC address."""
from __future__ import annotations

import ipaddress
import re
import secrets
import socket
import struct
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, node_ips, now_iso as _now_iso, number_between, read_json as _read_json, write_json as _write_json

_LOCK = threading.Lock()
_DHCP_MAGIC = b"\x63\x82\x53\x63"
_LAST_DHCP_PROBE_TS = 0.0


def build_dhcp_discover(xid: bytes | None = None, client_mac: bytes | None = None) -> tuple[bytes, bytes]:
    """Build a minimal RFC 2131 DHCPDISCOVER packet (returns (xid, packet_bytes))."""
    txid = xid if isinstance(xid, bytes) and len(xid) == 4 else secrets.token_bytes(4)
    mac = client_mac if isinstance(client_mac, bytes) and len(client_mac) == 6 else b"\x02\x5a\x39" + secrets.token_bytes(3)
    # op=1 (BOOTREQUEST), htype=1 (Ethernet), hlen=6, hops=0, xid, secs=0, flags=0x8000 (broadcast)
    hdr = struct.pack("!BBBB4sHH4s4s4s4s", 1, 1, 6, 0, txid, 0, 0x8000, b"\x00" * 4, b"\x00" * 4, b"\x00" * 4, b"\x00" * 4)
    chaddr = mac + b"\x00" * 10
    sname_file = b"\x00" * (64 + 128)
    opts = bytes([53, 1, 1, 55, 3, 1, 3, 6, 255])  # Option 53=DISCOVER, Option 55=Mask/Router/DNS, End
    pkt = hdr + chaddr + sname_file + _DHCP_MAGIC + opts
    if len(pkt) < 300:
        pkt += b"\x00" * (300 - len(pkt))
    return txid, pkt


def parse_dhcp_offer(raw: bytes, expected_xid: bytes | None = None, source_ip: str = "") -> dict[str, Any] | None:
    """Parse an RFC 2131 DHCPOFFER packet; returns server metadata dict or None."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 244:
        return None
    if raw[0] != 2:  # BOOTREPLY
        return None
    xid = bytes(raw[4:8])
    if expected_xid is not None and xid != expected_xid:
        return None
    if bytes(raw[236:240]) != _DHCP_MAGIC:
        return None
    yiaddr = socket.inet_ntoa(bytes(raw[16:20]))
    siaddr = socket.inet_ntoa(bytes(raw[20:24]))
    msg_type = 0
    server_id = ""
    subnet_mask = ""
    router_ip = ""
    lease_sec = 0
    i = 240
    n = len(raw)
    while i < n:
        opt = raw[i]
        i += 1
        if opt == 0:
            continue
        if opt == 255:
            break
        if i >= n:
            break
        olen = raw[i]
        i += 1
        if i + olen > n:
            break
        val = bytes(raw[i:i + olen])
        i += olen
        if opt == 53 and olen == 1:
            msg_type = val[0]
        elif opt == 54 and olen == 4:
            server_id = socket.inet_ntoa(val)
        elif opt == 1 and olen == 4:
            subnet_mask = socket.inet_ntoa(val)
        elif opt == 3 and olen >= 4:
            router_ip = socket.inet_ntoa(val[:4])
        elif opt == 51 and olen == 4:
            lease_sec = struct.unpack("!I", val)[0]
    if msg_type != 2:  # DHCPOFFER
        return None
    srv = server_id or (siaddr if siaddr != "0.0.0.0" else "") or str(source_ip or "")
    if not srv or srv == "0.0.0.0":
        return None
    return {
        "server_ip": srv,
        "offered_ip": yiaddr if yiaddr != "0.0.0.0" else "",
        "subnet_mask": subnet_mask,
        "router": router_ip,
        "lease_sec": lease_sec,
        "source_ip": str(source_ip or ""),
    }


def probe_dhcp_servers(
    timeout: float = 2.0,
    bind_ip: str = "0.0.0.0",
    client_port: int = 68,
    target_addr: str = "255.255.255.255",
    server_port: int = 67,
) -> dict[str, Any]:
    """Broadcast a DHCPDISCOVER and collect all responding DHCPOFFER server IPs."""
    txid, pkt = build_dhcp_discover()
    offers: list[dict[str, Any]] = []
    seen_servers: set[str] = set()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if target_addr == "255.255.255.255":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind((bind_ip, int(client_port)))
        sock.settimeout(0.25)
        sock.sendto(pkt, (target_addr, int(server_port)))
        deadline = time.monotonic() + max(0.2, min(10.0, float(timeout)))
        while time.monotonic() < deadline:
            try:
                data, addr = sock.recvfrom(2048)
            except socket.timeout:
                continue
            parsed = parse_dhcp_offer(data, expected_xid=txid, source_ip=addr[0])
            if parsed and parsed["server_ip"] not in seen_servers:
                seen_servers.add(parsed["server_ip"])
                offers.append(parsed)
    except OSError as exc:
        return {"ok": False, "error": str(exc), "servers": [], "offers": [], "probed_at": _now_iso()}
    finally:
        try:
            sock.close()
        except OSError:
            pass
    return {
        "ok": True,
        "servers": sorted(seen_servers),
        "offers": offers,
        "probed_at": _now_iso(),
    }


def _note_probe_error(data_dir: Path, error: str) -> None:
    with _LOCK:
        _write_json(_dhcp_arp_path(data_dir), {**get_dhcp_arp_config(data_dir), "last_probe_error": error})


def maybe_probe_rogue_dhcp(data_dir: Path, topology_loader: Any, alert_fn: Any) -> bool:
    """Background helper: probe for DHCP offers every 30 minutes when authorized servers are configured."""
    global _LAST_DHCP_PROBE_TS
    now = time.time()
    if (now - _LAST_DHCP_PROBE_TS) < 1800:
        return False
    cfg = get_dhcp_arp_config(data_dir)
    if not (cfg.get("authorized_dhcp_servers") or []):
        return False
    _LAST_DHCP_PROBE_TS = now
    probe = probe_dhcp_servers(timeout=1.5)
    if not probe.get("ok"):  # port 68 is taken (a DHCP client on this computer), or not allowed without root
        if cfg.get("last_probe_error") != probe["error"]:
            _note_probe_error(data_dir, probe["error"])
            raise RuntimeError(f"cannot ask for DHCP servers: {probe['error']}")  # logged once by the caller
        return False
    if cfg.get("last_probe_error"):
        _note_probe_error(data_dir, "")
    topo = topology_loader() if callable(topology_loader) else {}
    res = evaluate_dhcp_and_arp_guard(data_dir, topo, observed_dhcp_servers=probe["servers"])
    rogues = [a for a in (res.get("alerts") or []) if a.get("type") == "rogue_dhcp"]
    for r in rogues:
        alert_fn("rogue_dhcp", r["detail_params"]["ip"], r["detail_params"]["ip"], r["detail"])
    return True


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

        # Rogue DHCP check (merge explicitly observed servers with last probed servers)
        effective_observed = list(observed_dhcp_servers) if observed_dhcp_servers is not None else list(cfg.get("last_observed_dhcp_servers") or [])
        if observed_dhcp_servers is not None:
            cfg["last_observed_dhcp_servers"] = sorted({str(s).strip() for s in observed_dhcp_servers if str(s).strip()})
            cfg["last_dhcp_probe_at"] = _now_iso()
            _write_json(_dhcp_arp_path(data_dir), cfg)
        for srv_ip in effective_observed:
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
    body = req.body(allow_empty=True) or {}
    seen = body.get("observed_dhcp_servers")
    probe_res = None
    if body.get("probe") is True and seen is None:
        probe_res = probe_dhcp_servers(timeout=float(body.get("timeout") or 2.0))
        if probe_res.get("ok"):
            seen = probe_res["servers"]
    res = evaluate_dhcp_and_arp_guard(req.data_dir, req.topology(), observed_dhcp_servers=seen if isinstance(seen, list) else None)
    if probe_res is not None:
        res["dhcp_probe"] = probe_res
    req.send_result(res)


ROUTES = [
    ("GET", "/api/v59/dhcp-arp",          _route_state, "audit"),
    ("POST", "/api/v59/dhcp-arp/config",   _route_config, "audit"),
    ("POST", "/api/v59/dhcp-arp/evaluate", _route_evaluate, "audit"),
]
