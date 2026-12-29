"""Z9 Control Center: every site name it knows, for the site pickers (/api/v76/sites)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from z9_probe_hub import list_probes
from z9_rmm_agent import check_rmm_permission, known_rmm_sites, rmm_group_customer_scope
from z9_rmm_roles import in_scope


def _rows(where: dict[str, Any], key: str) -> list[Any]:
    """A list of the map; an imported map may hold anything there."""
    return where[key] if isinstance(where.get(key), list) else []


def known_sites(data_dir: Path, topo: dict[str, Any], group: str) -> list[dict[str, Any]]:
    """Map devices and networks, sites created from a picker (topology meta.sites), and what the RMM group may see: customers
    and endpoints within its customer scope, and network probes. Nothing is invented: no site means an empty list."""
    found: dict[str, dict[str, Any]] = {}

    def add(name: Any, source: str) -> None:
        nm = str(name or "").strip()[:64]
        if not nm:
            return
        rec = found.setdefault(nm.casefold(), {"name": nm, "sources": []})
        if source not in rec["sources"]:
            rec["sources"].append(source)

    for n in _rows(topo, "nodes"):
        if isinstance(n, dict):
            add(n.get("site"), "map")
    meta = topo.get("meta") if isinstance(topo.get("meta"), dict) else {}
    for net in _rows(meta, "networks"):
        if isinstance(net, dict):
            add(net.get("site"), "network")
    for nm in _rows(meta, "sites"):
        add(nm if isinstance(nm, str) else "", "created")
    if check_rmm_permission(data_dir, group, "rmm_view")[0]:
        scope = rmm_group_customer_scope(data_dir, group)
        for nm, src in known_rmm_sites(data_dir, scope):
            add(nm, src)
        for p in (list_probes(data_dir).get("probes") or []):
            if not p.get("revoked") and in_scope(scope, p.get("customerId"), p.get("siteName")):
                add(p.get("siteName"), "probe")
    return sorted(found.values(), key=lambda r: r["name"].casefold())


def _route_sites(req: Any) -> None:
    try:
        topo = req.topology()
    except Exception:
        topo = {}
    req.send(200, {"ok": True, "sites": known_sites(req.data_dir, topo, req.group())})


ROUTES = [
    ("GET", "/api/v76/sites", _route_sites, None),
]
