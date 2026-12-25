"""Routing and tunnels (/api/v39/routing-tunnels): BGP, OSPF and cloud tunnels in one overview."""
from __future__ import annotations

from typing import Any


def build_routing_tunnels_overview(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    tunnels: list[dict[str, Any]] = []
    # Check configured cloud & VPN integrations
    az = (saved or {}).get("azure") or {}
    if az.get("enabled"):
        tunnels.append({"provider": "Azure", "name": "Azure S2S VPN / ExpressRoute", "state": "configured", "detail": az.get("subscriptionId") or "Subscription"})
    gcp = (saved or {}).get("gcp") or {}
    if gcp.get("enabled"):
        tunnels.append({"provider": "GCP", "name": "Google Cloud VPN", "state": "configured", "detail": gcp.get("projectId") or "Project"})
    v33 = (saved or {}).get("v33Cloud") or {}
    if (v33.get("aws") or {}).get("enabled"):
        tunnels.append({"provider": "AWS", "name": "AWS Site-to-Site VPN", "state": "configured", "detail": (v33.get("aws") or {}).get("region") or "eu-north-1"})
    if (v33.get("cloudflare") or {}).get("enabled"):
        tunnels.append({"provider": "Cloudflare", "name": "Cloudflare Zero Trust Tunnels", "state": "configured", "detail": "cloudflared"})
    vpn = (saved or {}).get("vpnMesh") or {}
    if vpn.get("enabled"):
        tunnels.append({"provider": str(vpn.get("provider") or "Tailscale").title(), "name": "Live VPN Mesh", "state": "configured", "detail": vpn.get("tailnet") or "Mesh"})

    # Links on the map marked as vpn / wan / bgp. Their state is that of the two devices: nothing measures the tunnel itself.
    by_id = {str(n.get("id")): n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict)}
    for lk in (topology or {}).get("links") or []:
        ltype = str(lk.get("type") or "").lower()
        if any(k in ltype for k in ("vpn", "wan", "bgp", "ospf", "tunnel")):
            ends = [by_id.get(str(lk.get(k) or "")) or {} for k in ("from", "to")]
            on = [e.get("online") for e in ends]
            tunnels.append({
                "provider": ltype.upper(),
                "name": " ↔ ".join(str(e.get("label") or lk.get(k) or "?") for e, k in zip(ends, ("from", "to"))),
                "state": "down" if False in on else "up" if on == [True, True] else "configured",
                "detail": str(lk.get("label") or ""),
            })
    return {"ok": True, "tunnels": tunnels[:30]}


def _route_routing_tunnels(req: Any) -> None:
    saved = req.settings()
    req.send(200, build_routing_tunnels_overview(saved, req.topology()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v39/routing-tunnels", _route_routing_tunnels, None),
]
