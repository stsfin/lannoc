"""Settings of the VPN mesh (/api/v35/vpn-mesh/config) and of the VPN overlay card (/api/v25/vpn/config), which share one Tailscale key."""
from __future__ import annotations

from typing import Any


def get_vpn_mesh_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    v = (saved or {}).get("vpnMesh") or {}
    return {
        "enabled": bool(v.get("enabled", False)),
        "provider": str(v.get("provider") or "tailscale"),  # tailscale | headscale | netbird
        "baseUrl": str(v.get("baseUrl") or ""),
        "tailnet": str(v.get("tailnet") or "-"),
        "hasToken": bool(v.get("apiToken")),
    }


def save_vpn_mesh_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    v = dict((saved or {}).get("vpnMesh") or {})
    was = (v.get("provider") or "tailscale", v.get("baseUrl") or "")
    if "enabled" in body:
        v["enabled"] = bool(body.get("enabled"))
    if "provider" in body:
        p = str(body.get("provider") or "tailscale").strip().lower()
        v["provider"] = p if p in ("tailscale", "headscale", "netbird") else "tailscale"
    if "baseUrl" in body:
        v["baseUrl"] = str(body.get("baseUrl") or "").strip().rstrip("/")
    if "tailnet" in body:
        v["tailnet"] = str(body.get("tailnet") or "-").strip() or "-"
    if body.get("apiToken"):
        v["apiToken"] = str(body.get("apiToken")).strip()
    elif (v.get("provider") or "tailscale", v.get("baseUrl") or "") != was:
        v.pop("apiToken", None)  # the token of the old service is not sent to another one
    saved["vpnMesh"] = v
    return get_vpn_mesh_public_config(saved)


# The VPN overlay card (Services, /api/v25/vpn) and the VPN Mesh card (/api/v35/vpn-mesh) share one Tailscale API
# key, kept here in settings["vpnMesh"]. The overlay card used to keep its own copy in settings["vpnOverlay"].
def _mesh_is_other_provider(v: dict[str, Any]) -> bool:
    return bool(str(v.get("apiToken") or "").strip()) and str(v.get("provider") or "tailscale").lower() != "tailscale"


def migrate_vpn_overlay_key(saved: dict[str, Any]) -> bool:
    """Move the overlay card's old Tailscale key into vpnMesh, once. Returns True when settings changed.
    If VPN Mesh is set up for Headscale or NetBird there is no Tailscale slot, so the old key stays put."""
    old = (saved or {}).get("vpnOverlay")
    if not isinstance(old, dict) or not str(old.get("tailscaleApiKey") or "").strip():
        return False
    v = dict((saved or {}).get("vpnMesh") or {})
    if _mesh_is_other_provider(v):
        return False
    if not str(v.get("apiToken") or "").strip():
        v.setdefault("enabled", True)
        v["provider"] = "tailscale"
        v["apiToken"] = str(old["tailscaleApiKey"]).strip()
        if str(old.get("tailscaleTailnet") or "").strip():
            v["tailnet"] = str(old["tailscaleTailnet"]).strip()
    saved["vpnMesh"] = v
    rest = {k: x for k, x in old.items() if k not in ("tailscaleApiKey", "tailscaleTailnet")}
    if rest:
        saved["vpnOverlay"] = rest
    else:
        saved.pop("vpnOverlay", None)
    return True


def vpn_overlay_tailscale_config(saved: dict[str, Any]) -> dict[str, Any]:
    """The Tailscale key and tailnet the overlay card uses: the shared vpnMesh one when VPN Mesh is on Tailscale."""
    v = (saved or {}).get("vpnMesh") or {}
    if str(v.get("apiToken") or "").strip() and not _mesh_is_other_provider(v):
        tn = str(v.get("tailnet") or "-").strip()
        return {"tailscaleApiKey": str(v["apiToken"]).strip(), "tailscaleTailnet": "" if tn == "-" else tn}
    old = (saved or {}).get("vpnOverlay")
    return dict(old) if isinstance(old, dict) else {}


def save_vpn_overlay_config(saved: dict[str, Any], body: dict[str, Any]) -> None:
    """The overlay card's Save: into vpnMesh, unless VPN Mesh is set up for another provider (then the old place)."""
    tailnet = str(body.get("tailscaleTailnet") or "").strip()
    key = str(body.get("tailscaleApiKey") or "").strip()
    v = (saved or {}).get("vpnMesh") or {}
    if _mesh_is_other_provider(v):
        cur = dict(saved.get("vpnOverlay") or {}) if isinstance(saved.get("vpnOverlay"), dict) else {}
        cur["tailscaleTailnet"] = tailnet or cur.get("tailscaleTailnet") or ""
        if key:
            cur["tailscaleApiKey"] = key
        saved["vpnOverlay"] = cur
        return
    upd: dict[str, Any] = {"provider": "tailscale"}
    if tailnet:
        upd["tailnet"] = tailnet
    if key:
        upd["apiToken"] = key
        if "enabled" not in v:
            upd["enabled"] = True
    save_vpn_mesh_config(saved, upd)


def _route_vpn_mesh_config_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_vpn_mesh_public_config(req.settings())})


def _route_vpn_mesh_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_vpn_mesh_config(cur, body))})


def _route_vpn_overlay_save(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.update_settings(lambda cur: save_vpn_overlay_config(cur, body))
    req.send(200, {"ok": True})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v35/vpn-mesh/config",  _route_vpn_mesh_config_get,   None),
    ("POST", "/api/v35/vpn-mesh/config",  _route_vpn_mesh_config_post,  None),
    ("POST", "/api/v25/vpn/config", _route_vpn_overlay_save, None),
]
