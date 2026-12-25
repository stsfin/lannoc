"""Subnet calculator (/api/v62/ipam/calc): the size and the addresses of a network, and how it splits into smaller ones."""
from __future__ import annotations

import ipaddress
from typing import Any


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


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v62/ipam/calc",       _route_calc, None),
]
