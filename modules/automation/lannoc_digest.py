"""The network digest (/api/alerts/digest): the state of the map in numbers and names, sent to the alert channel."""
from __future__ import annotations

from typing import Any


def digest_facts(topo: dict[str, Any], wan_lat: dict[str, Any] | None = None) -> dict[str, Any]:
    """The numbers and names of a digest. The page writes them in the user's language."""
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    pools: list[str] = []
    certs: list[str] = []
    for n in nodes:
        name = n.get("label") or n.get("id")
        for p in ((n.get("metrics") or {}).get("pools") or []):
            if isinstance(p, dict) and str(p.get("status") or "ONLINE").upper() not in ("ONLINE", "HEALTHY"):
                pools.append(f"{name}: {p.get('name')} ({p.get('status')})")
        for s in (n.get("services") or []):
            days = (s.get("certDaysLeft") if s.get("certDaysLeft") is not None else s.get("tlsDaysLeft")) if isinstance(s, dict) else None
            if isinstance(days, int) and days <= 14:
                certs.append(f"{name}:{s.get('port')} ({days} d)")
    wan = wan_lat if isinstance(wan_lat, dict) and wan_lat.get("internetMs") is not None else {}
    return {"total": len(nodes), "online": sum(1 for n in nodes if n.get("online") is True),
            "offline": [str(n.get("label") or n.get("id")) for n in nodes if n.get("online") is False],
            "wanMs": wan.get("internetMs"), "lossPct": wan.get("lossPct") or 0, "pools": pools, "certs": certs}


def _first(items: list[str], most: int = 8) -> str:
    return ", ".join(items[:most]) + (f" +{len(items) - most}" if len(items) > most else "")


def build_digest_summary(facts: dict[str, Any]) -> str:
    """digest_facts() as one line for the webhook."""
    lines = [f"{facts['online']}/{facts['total']} online, {len(facts['offline'])} offline"]
    if facts["wanMs"] is not None:
        lines.append(f"WAN latency: {facts['wanMs']} ms (loss {facts['lossPct']}%)")
    for name, key in (("Offline", "offline"), ("Storage pools", "pools"), ("Expiring certificates", "certs")):
        if facts[key]:
            lines.append(f"{name}: {_first(facts[key])}")
    return " | ".join(lines)


def _route_digest(req: Any) -> None:
    facts = digest_facts(req.topology(), req.service("wan_latency").snapshot())
    msg = build_digest_summary(facts)
    res = req.service("alerts").send_now("digest", "Z9 Control Center", msg)
    req.send(200 if res["ok"] else 400, {**res, "summary": msg, "digest": facts})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("POST", "/api/alerts/digest", _route_digest, None),
]
