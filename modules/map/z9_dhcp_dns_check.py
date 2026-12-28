"""Whether the DHCP leases and the names in DNS agree with the map (/api/noc/dhcp-dns)."""
from __future__ import annotations

import collections
import concurrent.futures
import socket
from typing import Any

from z9_common import first_node_ip, node_ips, node_macs, has_address

DNS_CHECK_SEC = 5.0  # the answer goes out after this; names that took longer count as not found


def _dns_row(n: dict[str, Any], ptr: str, fwd: str) -> dict[str, Any]:
    ip = first_node_ip(n)
    return {
        "nodeId": n.get("id"),
        "label": str(n.get("label") or n.get("id") or ip),
        "ip": ip,
        "mac": n.get("mac") or "",
        "ptr": ptr,
        "forwardIp": fwd,
        "mismatch": bool(fwd and not has_address(n, fwd)),
        "unmapped": bool(n.get("discovered") and not n.get("manual")),
    }


def analyze_dhcp_and_dns(topo: dict[str, Any]) -> dict[str, Any]:
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    ip_owners: dict[str, list[str]] = collections.defaultdict(list)
    mac_owners: dict[str, list[str]] = collections.defaultdict(list)

    for n in nodes:
        lbl = str(n.get("label") or n.get("id") or "")
        for ip in node_ips(n):
            ip_owners[ip].append(lbl)  # two devices of the same name are still two
        for mac in node_macs(n):
            mac_owners[mac].append(lbl)

    ip_conflicts = [{"ip": ip, "devices": devs} for ip, devs in ip_owners.items() if len(devs) > 1]
    mac_conflicts = [{"mac": mac, "devices": devs} for mac, devs in mac_owners.items() if len(devs) > 1]

    # Parallel PTR / Forward DNS checks (cap at 60 nodes for speed). The system resolver has no timeout of its own to
    # set: socket.setdefaulttimeout() does not reach it and cut off every other connection of the server instead.
    check_nodes = [n for n in nodes if first_node_ip(n)][:60]

    def _dns_check(n: dict[str, Any]) -> dict[str, Any]:
        ip = first_node_ip(n)
        ptr = ""
        fwd = ""
        try:
            ptr = socket.gethostbyaddr(ip)[0]
            try:
                found = [a[4][0] for a in socket.getaddrinfo(ptr, None, type=socket.SOCK_STREAM) if (":" in a[4][0]) == (":" in ip)]
                fwd = next((a for a in found if has_address(n, a)), found[0] if found else "")
            except Exception:
                pass
        except Exception:
            pass
        return _dns_row(n, ptr, fwd)

    dns_rows: list[dict[str, Any]] = []
    if check_nodes:
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=len(check_nodes), thread_name_prefix="ptr")
        jobs = [pool.submit(_dns_check, n) for n in check_nodes]
        concurrent.futures.wait(jobs, timeout=DNS_CHECK_SEC)
        pool.shutdown(wait=False, cancel_futures=True)
        dns_rows = [j.result() if j.done() and not j.cancelled() else _dns_row(n, "", "") for n, j in zip(check_nodes, jobs)]

    return {
        "ok": True,
        "ipConflicts": ip_conflicts,
        "macConflicts": mac_conflicts,
        "dnsRows": dns_rows,
        "dnsTotal": sum(1 for n in nodes if first_node_ip(n)),
    }


def _route_dhcp_dns(req: Any) -> None:
    req.send(200, analyze_dhcp_and_dns(req.topology()))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/noc/dhcp-dns",         _route_dhcp_dns,         None),
]
