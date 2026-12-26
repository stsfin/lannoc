"""Subnet calculator (/api/v62/ipam/calc): the size and the addresses of a network, and how it splits into smaller ones."""
from __future__ import annotations

import ipaddress
from typing import Any

from lannoc_common import KeyedError


def calculate_subnet_cidr(cidr: str, split_prefix: int | None = None) -> dict[str, Any]:
    try:
        net = ipaddress.ip_network(str(cidr or "192.168.1.0/24").strip(), strict=False)
    except Exception as exc:
        return {"ok": False, "error_key": "ipamErrCidr", "error": f"Not a network in CIDR form: {exc}"}
    # computed, not listed (listing hosts() was skipped above 65536 addresses, and was wrong for IPv6)
    if net.version == 4 and net.prefixlen < 31:
        first_usable, last_usable = str(net.network_address + 1), str(net.broadcast_address - 1)
        usable_count = net.num_addresses - 2
    elif net.version == 6 and net.prefixlen < 127:
        # IPv6 has no broadcast; the subnet-router anycast address (the first one) is not a host
        first_usable, last_usable = str(net.network_address + 1), str(net.broadcast_address)
        usable_count = net.num_addresses - 1
    else:
        first_usable, last_usable = str(net.network_address), str(net.broadcast_address)
        usable_count = net.num_addresses
    subnets: list[str] = []
    subnet_total = 0
    split_error = ""
    split_params: dict[str, int] = {}
    if split_prefix is not None:
        sp = int(split_prefix)
        if net.prefixlen < sp <= net.max_prefixlen:
            subnet_total = 2 ** (sp - net.prefixlen)
            for idx, sub in enumerate(net.subnets(new_prefix=sp)):
                if idx >= 256:
                    break
                subnets.append(str(sub))
        else:
            split_params = {"min": net.prefixlen, "max": net.max_prefixlen}
            split_error = f"Split prefix must be longer than /{net.prefixlen} and at most /{net.max_prefixlen}"
    return {
        "ok": True,
        "cidr": str(net),
        "network": str(net.network_address),
        "broadcast": str(net.broadcast_address),
        "netmask": str(net.netmask),
        "prefixlen": net.prefixlen,
        "total_addresses": net.num_addresses,
        "usable_hosts": usable_count,
        "usable_text": str(usable_count),  # a browser rounds the size of an IPv6 network
        "first_usable": first_usable,
        "last_usable": last_usable,
        "subnets": subnets,
        "subnet_total": subnet_total,  # the list stops at 256; this says how many there are
        "split_error": split_error,
        **({"split_error_key": "ipamErrSplit", "split_error_params": split_params} if split_error else {}),
    }


def _route_calc(req: Any) -> None:
    split = req.query("split").strip()
    req.send_result(calculate_subnet_cidr(req.query("cidr", "192.168.1.0/24"), split_prefix=int(split) if split.isdigit() else None))


def plan_cidr_subnets(supernet_str: str, new_prefix: int) -> dict[str, Any]:
    try:
        net = ipaddress.IPv4Network(str(supernet_str or "10.10.0.0/22").strip(), strict=False)
    except ValueError as exc:
        raise KeyedError("ipamErrCidr", f"Not a network in CIDR form: {exc}") from exc
    npfx = int(new_prefix or 24)
    if npfx < net.prefixlen or npfx > 30:
        raise KeyedError("ipamErrSplit", f"New prefix /{npfx} must be between /{net.prefixlen} and /30", {"min": net.prefixlen, "max": 30})
    subs = []
    for idx, sub in enumerate(net.subnets(new_prefix=npfx)):
        if idx >= 32:
            break
        # Counted, not listed: a /8 has 16 million addresses. The longest prefix here is /30, so there are always two hosts.
        usable = sub.num_addresses - 2
        gw = str(sub.network_address + 1)
        dhcp_start = str(sub.network_address + 10) if usable > 10 else str(sub.network_address + 2)
        dhcp_end = str(sub.broadcast_address - 1)
        subs.append({
            "vlanSuggest": 10 * (idx + 1),
            "cidr": str(sub),
            "network": str(sub.network_address),
            "gateway": gw,
            "dhcpRange": f"{dhcp_start} – {dhcp_end}",
            "broadcast": str(sub.broadcast_address),
            "usable": usable,
        })
    return {"ok": True, "supernet": str(net), "newPrefix": npfx, "subnets": subs, "total": 2 ** (npfx - net.prefixlen)}


def _route_cidr_plan(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, plan_cidr_subnets(str(body.get("supernet") or "10.10.0.0/22"), int(body.get("newPrefix") or 24)))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v62/ipam/calc",       _route_calc, None),
    ("POST", "/api/v40/cidr/plan",          _route_cidr_plan,          None, "signed_in"),
]
