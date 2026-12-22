"""Is the server there, which version runs, and what can it do: asked by the UI, the agents and health checks before
anyone signs in."""
from __future__ import annotations

import sys
from typing import Any

import lannoc_asus_sync

CAPABILITIES = ("quick-scan", "save-topology", "wol", "new-devices", "settings", "history", "backups", "service-check", "alerts",
                "mac-lookup", "diagnostics", "wan-latency", "node-metrics", "images", "auth", "dirigera")


def _route_ping(req: Any) -> None:
    router = req.service("home_router")["client"]
    has_router = bool(router and router.is_configured)
    caps = list(CAPABILITIES)
    if has_router:
        caps.append("asus-sync")
        if lannoc_asus_sync.router_type(req.settings()) == "asus":
            caps.append("asus-live")
    branch, sha = req.service("build")
    get_new_macs, _ = req.service("new_macs")
    req.send(200, {
        "ok": True,
        "service": "lanmap",
        "version": req.service("app_version"),
        "buildBranch": branch,
        "buildSha": sha,
        "platform": sys.platform,
        "capabilities": caps,
        "asusConfigured": has_router,
        "dirigeraConfigured": bool(req.service("smart_home")["dirigera"].is_configured),
        "newMacCount": len(get_new_macs()),
    })


ROUTES = [
    ("GET", "/api/ping", _route_ping, None),  # answers without sign-in
]
