"""The map and its measurements for Prometheus (/metrics)."""
from __future__ import annotations

import math
from typing import Any

from lannoc_common import to_float as _to_float


def format_prometheus_metrics(topo: dict[str, Any], wan_lat: dict[str, Any] | None = None) -> str:
    """The map and its measurements in the Prometheus text format. Every series has to be there once: Prometheus keeps
    only the first of two equal ones, so a pool carries the device it is on."""
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    rt = (topo.get("meta") or {}).get("router") or {}
    series: dict[str, tuple[str, list[str]]] = {}

    def add(name: str, about: str, value: Any, **labels: Any) -> None:
        number = _to_float(value)
        if number is None or not math.isfinite(number):
            return
        esc = lambda v: str(v).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')
        shown = ",".join(f'{k}="{esc(v)}"' for k, v in labels.items())
        text = str(int(number)) if number == int(number) else repr(number)
        series.setdefault(name, (about, []))[1].append(f"{name}{{{shown}}} {text}" if shown else f"{name} {text}")

    add("lanmap_nodes_total", "Devices on the map", len(nodes))
    add("lanmap_nodes_online", "Devices online", sum(1 for n in nodes if n.get("online") is True))
    add("lanmap_nodes_offline", "Devices offline", sum(1 for n in nodes if n.get("online") is False))
    add("lanmap_wan_rx_mbps", "Internet download now, Mbit/s", rt.get("wanDownMbps"))
    add("lanmap_wan_tx_mbps", "Internet upload now, Mbit/s", rt.get("wanUpMbps"))
    add("lanmap_wan_latency_ms", "Round trip to the internet, ms", (wan_lat or {}).get("internetMs"))
    for n in nodes:
        seen: set[str] = set()
        pools = (n.get("metrics") or {}).get("pools") if isinstance(n.get("metrics"), dict) else None
        for p in pools if isinstance(pools, list) else []:
            pool = str(p.get("name") or "pool") if isinstance(p, dict) else ""
            if not pool or pool in seen:
                continue
            seen.add(pool)
            where = {"nas": n.get("label") or n.get("id"), "node": n.get("id"), "pool": pool}
            add("lanmap_truenas_pool_free_bytes", "Free space of the pool, bytes", p.get("freeBytes"), **where)
            add("lanmap_truenas_pool_healthy", "1 when the pool is healthy", int(p.get("healthy") is not False and str(p.get("status") or "ONLINE").upper() in ("ONLINE", "HEALTHY")), **where)
    return "".join(f"# HELP {name} {about}\n# TYPE {name} gauge\n" + "\n".join(rows) + "\n" for name, (about, rows) in series.items())


def _route_metrics(req: Any) -> None:
    txt = format_prometheus_metrics(req.topology(), req.service("wan_latency").snapshot())
    req.send_bytes(200, "text/plain; version=0.0.4; charset=utf-8", txt.encode("utf-8"))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/metrics", _route_metrics, None),
]
